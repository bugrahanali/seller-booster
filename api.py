"""Seller Booster API. Çalıştır: uvicorn api:app --port 8000"""

import hashlib
import json
import logging
import threading
import time
import uuid
from dataclasses import asdict, fields
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv()

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import analyzer
import apify_runner
import auth
import db
import stats
import topics as topics_mod
from marketplaces import ordered_marketplaces

# uvicorn'un kendi log kanalı: Render loglarında görünür
logger = logging.getLogger("uvicorn.error")

# Giriş gerektirmeyen API yolları. Geri kalan her /api isteği oturum ister.
PUBLIC_PATHS = {"/api/auth/login", "/api/auth/demo", "/api/auth/logout", "/api/health"}


def auth_guard(request: Request) -> None:
    """Her uç noktadan önce çalışır. Kural tek yerde:
    - oturum yoksa 401,
    - okuma (GET) herkese açık, veri değiştiren ya da para harcayan istek (POST/PATCH/DELETE) sadece admin.
    Yeni bir uç nokta eklendiğinde varsayılan olarak korunur; ayrıca işaretlemek gerekmez."""
    path = request.url.path
    if not path.startswith("/api/") or path in PUBLIC_PATHS:
        return
    user = auth.read_token(request.cookies.get(auth.COOKIE_NAME))
    if user is None:
        raise HTTPException(status_code=401, detail="Oturum yok ya da süresi doldu. Tekrar giriş yap.")
    if request.method in auth.WRITE_METHODS and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Demo hesabında bu işlem kapalı.")
    request.state.user = user


app = FastAPI(title="Seller Booster", dependencies=[Depends(auth_guard)])
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_jobs: dict[str, dict] = {}
_jobs_lock = threading.Lock()
_SITE_TO_ACTOR = {site: key for key, site in apify_runner.ACTOR_SITES.items()}
_OPTION_FIELDS = {f.name for f in fields(apify_runner.ScrapeOptions)}
CACHE_HOURS = 6


class ScrapeRequest(BaseModel):
    actor_key: str
    mode: str
    max_results: int = 20
    product_urls: list[str] = Field(default_factory=list)
    listing_urls: list[str] = Field(default_factory=list)
    keyword: str = ""
    marketplaces: list[str] = Field(default_factory=list)
    my_url: str = ""
    include_details: bool = False
    include_reviews: bool = False
    max_reviews: int = 20
    include_qna: bool = False
    max_qna: int = 10

    def options(self) -> apify_runner.ScrapeOptions:
        return apify_runner.ScrapeOptions(**self.model_dump(include=set(ScrapeRequest.model_fields)))


class JobRequest(ScrapeRequest):
    auto_analyze: bool = True
    force_refresh: bool = False
    topic_id: int | None = None
    new_topic_name: str | None = None


class DeepenRequest(BaseModel):
    product_ids: list[int]
    include_details: bool = False
    include_reviews: bool = True
    max_reviews: int = 20
    include_qna: bool = False
    max_qna: int = 10
    skip_recent_reviews: bool = True


class RenameRequest(BaseModel):
    name: str


class MergeRequest(BaseModel):
    target_id: int


class MoveKeyRequest(BaseModel):
    target_id: int | None = None
    new_name: str | None = None


class RefreshRequest(BaseModel):
    force: bool = False


class ProductIdsRequest(BaseModel):
    product_ids: list[int]


# ---------------------------------------------------------------- yardımcılar

def _signature(opts: apify_runner.ScrapeOptions) -> str:
    d = asdict(opts)
    d["keyword"] = d["keyword"].lower()
    return hashlib.sha1(json.dumps(d, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _validated(req: ScrapeRequest) -> apify_runner.ScrapeOptions:
    try:
        return apify_runner.validate(req.options())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


def _new_job(kind: str) -> dict:
    job = {"id": uuid.uuid4().hex[:12], "kind": kind, "status": "running", "message": "Başlatılıyor",
           "run_id": None, "topic_id": None, "error": None, "analysis_error": None, "timeout_note": None,
           "started_at": time.time(), "result_count": None}
    with _jobs_lock:
        _jobs[job["id"]] = job
    return job


def _update(job: dict, **kw) -> None:
    with _jobs_lock:
        job.update(kw)


def _platform_of(product: dict) -> str:
    host = product.get("marketplace") or urlparse(product.get("url") or "").netloc
    return _SITE_TO_ACTOR.get(host, host or "diger")


def _actor_for_product(product: dict) -> str:
    host = product.get("marketplace") or urlparse(product.get("url") or "").netloc
    return _SITE_TO_ACTOR.get(host, "generic")


def _topic_or_404(topic_id: int) -> dict:
    detail = db.topic_detail(topic_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Konu bulunamadı.")
    return detail


def _current(products: list[dict]) -> list[dict]:
    return [p for p in products if p.get("in_latest")] or products


def _platform_stats(products: list[dict]) -> dict:
    groups: dict[str, list[dict]] = {}
    for p in products:
        groups.setdefault(_platform_of(p), []).append(p)
    if len(groups) < 2:
        return {}
    out = {}
    for key, items in groups.items():
        s = stats.market_stats(items)
        out[key] = {k: s[k] for k in ("count", "currency", "price", "rating", "review_count", "flags_pct", "brand_count", "seller_count")}
    return out


def _topic_changes(detail: dict, platform: str | None = None) -> dict | None:
    merged = {"scopes": [], "counts": {}, "items": [], "per_product": {}}
    runs = {r["id"]: r for r in detail["runs"]}
    pairs = []
    for latest, prev in detail["previous_run_ids"].items():
        latest, prev = int(latest), int(prev)
        actor = runs[latest]["actor"]
        if platform and actor != platform and not (platform not in apify_runner.ACTORS and actor == "generic"):
            continue
        pairs.append((latest, prev))
    products = detail["_run_products"]  # topic_detail zaten getirdi; ayrı sorgu yok
    for latest, prev in pairs:
        diff = stats.compare(products[latest], products[prev])
        merged["scopes"].append({"label": runs[latest]["label"], "actor": runs[latest]["actor"],
                                 "latest_at": runs[latest]["created_at"], "previous_at": runs[prev]["created_at"]})
        for k, v in diff["counts"].items():
            merged["counts"][k] = merged["counts"].get(k, 0) + v
        merged["items"].extend(diff["items"])
        merged["per_product"].update(diff["per_product"])
    return merged if merged["scopes"] else None


def _actor_of_qp(qp: dict) -> str:
    return (qp or {}).get("actor_key") or (qp or {}).get("actor") or "trendyol"


def _topic_query_summary(detail: dict) -> dict:
    return {"konu": detail["name"], "aramalar": [k["display"] for k in detail["keys"]],
            "platformlar": sorted({r["actor"] for r in detail["runs"]})}


def _analyze_topic(detail: dict, kind: str) -> dict:
    products = _current(detail["products"])
    if not products:
        raise HTTPException(status_code=400, detail="Bu konuda ürün yok.")
    market = stats.market_stats(products)
    if kind == "market":
        return analyzer.market_analysis(products, market, _topic_query_summary(detail), _topic_changes(detail),
                                        _platform_stats(products))
    if kind == "positioning":
        position = stats.positioning(products)
        if not position:
            raise HTTPException(status_code=400, detail="Bu konuda 'benim ürünüm' yok.")
        return analyzer.positioning_analysis(products, market, position)
    if kind == "reviews":
        return analyzer.review_mining(detail["products"], detail["content"])
    raise HTTPException(status_code=404, detail="Bilinmeyen analiz türü.")


def _auto_analyze(topic_id: int, job: dict) -> None:
    _update(job, message="AI analizi hazırlanıyor")
    try:
        detail = db.topic_detail(topic_id)
        db.save_topic_analysis(topic_id, "market", _analyze_topic(detail, "market"))
        if stats.positioning(_current(detail["products"])):
            db.save_topic_analysis(topic_id, "positioning", _analyze_topic(detail, "positioning"))
    except (analyzer.AnalysisError, HTTPException) as e:
        _update(job, analysis_error=getattr(e, "detail", None) or str(e))


def _scrape_and_save(job: dict, opts: apify_runner.ScrapeOptions, signature: str,
                     topic_id: int | None, new_topic_name: str | None) -> tuple[int | None, int | None, int]:
    result = apify_runner.run_scrape(opts)
    if not result.products:
        return None, None, 0
    if result.timed_out:
        _update(job, timeout_note=f"{apify_runner.RUN_TIMEOUT_SECS} saniye sınırına takıldı; "
                                  f"o ana kadar gelen {len(result.products)} ürün kaydedildi.")
    params = {**asdict(opts), "signature": signature, "timed_out": result.timed_out}
    run_id = db.save_scrape(opts.mode, params, result, my_url=opts.my_url or None)
    topic_id = db.assign_run_topic(run_id, topic_id, new_topic_name)
    return run_id, topic_id, len(result.products)


def _scrape_worker(job: dict, opts, auto_analyze: bool, signature: str, topic_id, new_topic_name) -> None:
    try:
        _update(job, message="Apify taraması sürüyor")
        run_id, topic_id, count = _scrape_and_save(job, opts, signature, topic_id, new_topic_name)
        if run_id is None:
            msg = "Sonuç gelmedi. Aktör bazen ilk denemede boş dönüyor, tekrar dene."
            _update(job, status="empty", message=msg)
            return
        _update(job, run_id=run_id, topic_id=topic_id, result_count=count)
        if auto_analyze:
            _auto_analyze(topic_id, job)
        _update(job, status="done", message="Tamamlandı")
    except Exception as e:  # noqa: BLE001
        _update(job, status="error", error=str(e), message="Hata")


# ---------------------------------------------------------------- derinleştirme

def _plan_deepen(topic_id: int, req: DeepenRequest) -> tuple[list[apify_runner.ScrapeOptions], int]:
    """Seçili ürünleri platformlarına göre böler; yorumu son 7 günde çekilenler yorumsuz çekilir."""
    detail = _topic_or_404(topic_id)
    chosen = [p for p in detail["products"] if p["product_id"] in set(req.product_ids)]
    if not chosen:
        raise HTTPException(status_code=400, detail="En az bir ürün seç.")
    if not (req.include_details or req.include_reviews or req.include_qna):
        raise HTTPException(status_code=400, detail="Detay, yorum ya da soru-cevaptan en az birini seç.")

    recent = set()
    if req.include_reviews and req.skip_recent_reviews:
        recent = db.products_with_recent_reviews([p["product_id"] for p in chosen])

    groups: dict[str, list[dict]] = {}
    for p in chosen:
        groups.setdefault(_actor_for_product(p), []).append(p)

    batches = []
    for actor_key, products in groups.items():
        supports = apify_runner.PRICES[actor_key]["review"] is not None

        def make(items: list[dict], with_reviews: bool) -> apify_runner.ScrapeOptions:
            opts = apify_runner.ScrapeOptions(
                actor_key=actor_key, mode="product_urls", max_results=len(items),
                product_urls=[p["url"] for p in items],
                marketplaces=[apify_runner.ACTOR_SITES.get(actor_key) or items[0].get("marketplace") or ""],
                include_details=req.include_details, include_reviews=with_reviews and supports,
                max_reviews=req.max_reviews, include_qna=req.include_qna and supports, max_qna=req.max_qna,
            )
            try:
                return apify_runner.validate(opts)
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e)) from e

        fresh = [p for p in products if p["product_id"] not in recent]
        stale = [p for p in products if p["product_id"] in recent]
        wants_other = req.include_details or (req.include_qna and supports)
        if fresh and (wants_other or (req.include_reviews and supports)):
            batches.append(make(fresh, req.include_reviews))
        if stale and wants_other:
            batches.append(make(stale, False))
    return batches, len([p for p in chosen if p["product_id"] in recent])


def _combine_estimates(batches: list[apify_runner.ScrapeOptions], note: str | None = None, skipped: int = 0) -> dict:
    lines: dict[str, dict] = {}
    for opts in batches:
        for line in apify_runner.estimate_cost(opts)["lines"]:
            agg = lines.setdefault(line["label"], {**line, "qty": 0, "subtotal": 0})
            agg["qty"] += line["qty"]
            agg["subtotal"] = round(agg["subtotal"] + line["subtotal"], 4)
    total = round(sum(line["subtotal"] for line in lines.values()), 4)
    return {"total_usd": total, "lines": list(lines.values()), "note": note, "skipped": skipped, "nothing_to_do": not batches}


def _deepen_worker(job: dict, topic_id: int, batches: list[apify_runner.ScrapeOptions], skipped: int) -> None:
    try:
        reviews = qna = products = 0
        timed_out = False
        for i, opts in enumerate(batches, 1):
            _update(job, message=f"Seçili ürünler derinleştiriliyor ({i}/{len(batches)})")
            result = apify_runner.run_scrape(opts)
            timed_out = timed_out or result.timed_out
            db.save_scrape("deepen", {**asdict(opts), "timed_out": result.timed_out}, result, topic_id=topic_id)
            reviews += sum(1 for c in result.content if c["kind"] == "review")
            qna += sum(1 for c in result.content if c["kind"] == "qna")
            products += len(result.products)
        note = f" · {skipped} ürünün yorumları son 7 günde çekildiği için atlandı" if skipped else ""
        if timed_out:
            note += f" · {apify_runner.RUN_TIMEOUT_SECS} sn sınırına takıldı, gelenler kaydedildi"
        _update(job, topic_id=topic_id, status="done", result_count=products,
                message=f"Tamamlandı: {reviews} yeni yorum, {qna} soru-cevap{note}")
    except Exception as e:  # noqa: BLE001
        _update(job, status="error", error=str(e), message="Hata")


# ---------------------------------------------------------------- konuyu yenile

def _plan_refresh(topic_id: int, force: bool) -> tuple[list[apify_runner.ScrapeOptions], list[str]]:
    detail = _topic_or_404(topic_id)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    batches, notes = [], []
    for run in detail["runs"]:
        if not run["latest"]:
            continue
        if run["mock"]:
            notes.append(f"'{run['label']}' sahte test verisi, yenilenmedi.")
            continue
        if not force and now - datetime.fromisoformat(run["created_at"]) < timedelta(hours=CACHE_HOURS):
            notes.append(f"'{run['label']}' ({apify_runner.ACTOR_LABELS.get(run['actor'], run['actor'])}) son {CACHE_HOURS} saatte zaten çekildi.")
            continue
        qp = db.get_run(run["id"])["query_params"]
        opts = apify_runner.ScrapeOptions(**{k: v for k, v in qp.items() if k in _OPTION_FIELDS})
        if not opts.actor_key:
            opts.actor_key = _actor_of_qp(qp)
        opts.mode = run["mode"]
        try:
            batches.append(apify_runner.validate(opts))
        except ValueError as e:
            notes.append(f"'{run['label']}' yenilenemedi: {e}")
    return batches, notes


def _refresh_worker(job: dict, topic_id: int, batches: list[apify_runner.ScrapeOptions]) -> None:
    try:
        total = 0
        for i, opts in enumerate(batches, 1):
            _update(job, message=f"Konu yenileniyor ({i}/{len(batches)}: {opts.keyword or opts.mode})")
            _, _, count = _scrape_and_save(job, opts, _signature(opts), topic_id, None)
            total += count
        _update(job, topic_id=topic_id, result_count=total)
        if total:
            _auto_analyze(topic_id, job)
        _update(job, status="done" if total else "empty",
                message="Tamamlandı" if total else "Yenilemede sonuç gelmedi, tekrar dene.")
    except Exception as e:  # noqa: BLE001
        _update(job, status="error", error=str(e), message="Hata")


# ---------------------------------------------------------------- giriş

class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


@app.get("/api/health")
def health(db_check: bool = Query(False, alias="db")):
    """Barındırma servisinin "sunucu ayakta mı" kontrolü. Varsayılan hali veritabanına dokunmaz.
    `?db=1` ile veritabanı bağlantısını da dener; hata olursa sadece hatanın türünü döner
    (ayrıntı, adres ya da şifre değil), ayrıntı sunucu loguna yazılır."""
    if not db_check:
        return {"ok": True}
    try:
        db.ping()
    except Exception as e:  # noqa: BLE001
        logger.exception("Veritabanı kontrolü başarısız")
        return JSONResponse(status_code=503, content={"ok": False, "db": type(e).__name__})
    return {"ok": True, "db": "ok"}


@app.post("/api/auth/login")
def login(req: LoginRequest, response: Response):
    username = req.username.strip()
    auth.check_login_allowed(username)
    user = db.get_user(username)
    # Kullanıcı yoksa da sahte bir özetle aynı hesap yapılır, cevap süresi ele vermesin.
    ok = auth.verify_password(req.password, user["password_hash"] if user else auth.dummy_hash())
    if not user or not ok or user["role"] not in auth.ROLES:
        auth.record_failure(username)
        raise HTTPException(status_code=401, detail="Kullanıcı adı ya da şifre hatalı.")
    auth.clear_failures(username)
    auth.set_session_cookie(response, user["username"], user["role"])
    return {"username": user["username"], "role": user["role"]}


@app.post("/api/auth/demo")
def demo_login(response: Response):
    if not auth.DEMO_ENABLED:
        raise HTTPException(status_code=404, detail="Demo girişi kapalı.")
    auth.set_session_cookie(response, "demo", "demo")
    return {"username": "demo", "role": "demo"}


@app.post("/api/auth/logout")
def logout(response: Response):
    auth.clear_session_cookie(response)
    return {"ok": True}


@app.get("/api/auth/me")
def me(request: Request):
    return request.state.user


# ---------------------------------------------------------------- uç noktalar

@app.get("/api/meta")
def meta():
    return {
        "actors": [
            {
                "key": k,
                "label": apify_runner.ACTOR_LABELS[k],
                "site": apify_runner.ACTOR_SITES.get(k),
                "prices": apify_runner.PRICES[k],
                "min_results": apify_runner.TR_MIN_LIMIT if k != "generic" else 1,
                "supports_reviews": apify_runner.PRICES[k]["review"] is not None,
                "packages": apify_runner.PACKAGE_INFO[k],
            }
            for k in apify_runner.ACTORS
        ],
        "marketplaces": ordered_marketplaces(),
        "max_results": apify_runner.MAX_PRODUCTS,
        "max_content": apify_runner.MAX_CONTENT_PER_PRODUCT,
        "run_timeout_secs": apify_runner.RUN_TIMEOUT_SECS,
    }


@app.post("/api/estimate")
def estimate(req: ScrapeRequest):
    return apify_runner.estimate_cost(_validated(req))


@app.post("/api/topics/resolve")
def resolve_topic(req: ScrapeRequest):
    return db.resolve_topic(req.model_dump())


@app.post("/api/jobs")
def start_job(req: JobRequest):
    opts = _validated(req)
    signature = _signature(opts)
    if not req.force_refresh:
        recent = db.find_recent_run(signature, CACHE_HOURS)
        if recent:
            return {"cached": recent}
    job = _new_job("scrape")
    threading.Thread(target=_scrape_worker,
                     args=(job, opts, req.auto_analyze, signature, req.topic_id, req.new_topic_name),
                     daemon=True).start()
    return {"job": job}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    with _jobs_lock:
        job = _jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="İş bulunamadı.")
        return {**job, "elapsed": round(time.time() - job["started_at"])}


@app.get("/api/topics")
def topics():
    return db.list_topics()


@app.get("/api/topics/{topic_id}")
def topic(topic_id: int, platform: str | None = None):
    detail = _topic_or_404(topic_id)
    all_products = detail["products"]
    counts: dict[str, int] = {}
    for p in all_products:
        key = _platform_of(p)
        counts[key] = counts.get(key, 0) + 1
    products = [p for p in all_products if not platform or _platform_of(p) == platform]
    current = _current(products)
    detail["platforms"] = [{"key": k, "count": v} for k, v in sorted(counts.items(), key=lambda kv: -kv[1])]
    detail["platform"] = platform
    detail["products"] = products
    detail["stats"] = stats.market_stats(current) if current else None
    detail["platform_stats"] = _platform_stats(_current(all_products)) if not platform else {}
    detail["positioning"] = stats.positioning(current)
    detail["changes"] = _topic_changes(detail, platform)
    detail.pop("_run_products")
    return detail


@app.patch("/api/topics/{topic_id}")
def rename_topic(topic_id: int, req: RenameRequest):
    _topic_or_404(topic_id)
    db.rename_topic(topic_id, req.name)
    return {"ok": True}


@app.post("/api/topics/{topic_id}/merge")
def merge_topic(topic_id: int, req: MergeRequest):
    _topic_or_404(topic_id)
    _topic_or_404(req.target_id)
    db.merge_topics(topic_id, req.target_id)
    return {"topic_id": req.target_id}


@app.post("/api/topic-keys/{key_id}/move")
def move_key(key_id: int, req: MoveKeyRequest):
    try:
        return {"topic_id": db.move_key(key_id, req.target_id, req.new_name)}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@app.post("/api/topics/{topic_id}/analyze/{kind}")
def analyze_topic(topic_id: int, kind: str):
    detail = _topic_or_404(topic_id)
    try:
        data = _analyze_topic(detail, kind)
    except analyzer.AnalysisError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    db.save_topic_analysis(topic_id, kind, data)
    return {"data": data}


@app.post("/api/topics/{topic_id}/deepen/estimate")
def deepen_estimate(topic_id: int, req: DeepenRequest):
    batches, skipped = _plan_deepen(topic_id, req)
    note = f"{skipped} ürünün yorumları son 7 günde çekilmiş, tekrar çekilmeyecek." if skipped else None
    return _combine_estimates(batches, note, skipped)


@app.post("/api/topics/{topic_id}/deepen")
def deepen(topic_id: int, req: DeepenRequest):
    batches, skipped = _plan_deepen(topic_id, req)
    if not batches:
        raise HTTPException(status_code=400, detail="Seçili ürünler için çekilecek yeni veri yok. "
                                                    "Yorumlar son 7 günde çekildiyse 'son 7 günü atla' kutusunu kapat.")
    job = _new_job("deepen")
    threading.Thread(target=_deepen_worker, args=(job, topic_id, batches, skipped), daemon=True).start()
    return {"job": job}


@app.post("/api/topics/{topic_id}/refresh/estimate")
def refresh_estimate(topic_id: int, req: RefreshRequest):
    batches, notes = _plan_refresh(topic_id, req.force)
    estimate = _combine_estimates(batches, " ".join(notes) or None)
    estimate["searches"] = [
        f"{topics_mod.key_for_query(asdict(o))['display']} · {apify_runner.ACTOR_LABELS[o.actor_key]}" for o in batches
    ]
    return estimate


@app.post("/api/topics/{topic_id}/refresh")
def refresh(topic_id: int, req: RefreshRequest):
    batches, notes = _plan_refresh(topic_id, req.force)
    if not batches:
        raise HTTPException(status_code=400, detail=" ".join(notes) or "Yenilenecek arama yok.")
    job = _new_job("refresh")
    threading.Thread(target=_refresh_worker, args=(job, topic_id, batches), daemon=True).start()
    return {"job": job}


@app.post("/api/topics/{topic_id}/exclude")
def exclude_products(topic_id: int, req: ProductIdsRequest):
    _topic_or_404(topic_id)
    return {"changed": db.set_excluded(topic_id, req.product_ids, True)}


@app.post("/api/topics/{topic_id}/include")
def include_products(topic_id: int, req: ProductIdsRequest):
    _topic_or_404(topic_id)
    return {"changed": db.set_excluded(topic_id, req.product_ids, False)}


@app.get("/api/runs/{run_id}/delete-preview")
def delete_run_preview(run_id: int):
    preview = db.delete_run_preview(run_id)
    if preview is None:
        raise HTTPException(status_code=404, detail="Tarama bulunamadı.")
    return preview


@app.delete("/api/runs/{run_id}")
def delete_run(run_id: int):
    try:
        return db.delete_run(run_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@app.get("/api/products/{product_id}/history")
def history(product_id: int):
    return db.get_price_history(product_id)


# ---------------------------------------------------------------- ön yüz (canlıda)
# `npm run build` çıktısı varsa ön yüzü de bu sunucu verir: tek adres, tek servis.
# Yerelde geliştirirken dist yoktur, ön yüzü Vite (5173) verir.

_DIST = Path(__file__).resolve().parent / "frontend" / "dist"

if _DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Bulunamadı.")
        candidate = (_DIST / full_path).resolve()
        if full_path and candidate.is_file() and _DIST in candidate.parents:
            return FileResponse(candidate)
        # /konu/3 gibi ön yüz yolları: React Router karşılasın diye index.html
        return FileResponse(_DIST / "index.html")
