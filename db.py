"""PostgreSQL (Supabase): taramalar, ürünler, fiyat geçmişi, yorum/soru-cevap, AI analizleri."""

import json
import threading
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    distinct,
    func,
    select,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Session, defer, relationship

import apify_runner
import topics as topics_mod

_engine = None
_engine_lock = threading.Lock()


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Topic(Base):
    __tablename__ = "topics"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    created_at = Column(DateTime, default=_now)


class TopicKey(Base):
    __tablename__ = "topic_keys"

    id = Column(Integer, primary_key=True)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=False)
    key_norm = Column(String, unique=True, nullable=False)
    display = Column(String, nullable=False)
    kind = Column(String, nullable=False)


class ScrapeRun(Base):
    __tablename__ = "scrape_runs"

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=_now)
    mode = Column(String, nullable=False)
    query_params = Column(JSON, nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=True)

    snapshots = relationship("ProductSnapshot", back_populates="run")
    analyses = relationship("AiAnalysis", back_populates="run")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True)
    source_url = Column(String, unique=True, nullable=False)
    marketplace = Column(String, nullable=True)
    name = Column(String, nullable=True)
    brand = Column(String, nullable=True)
    image_url = Column(String, nullable=True)
    external_id = Column(String, nullable=True)
    category = Column(String, nullable=True)
    details = Column(JSON, nullable=True)

    snapshots = relationship("ProductSnapshot", back_populates="product")


class ProductSnapshot(Base):
    __tablename__ = "product_snapshots"

    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    run_id = Column(Integer, ForeignKey("scrape_runs.id"), nullable=False)
    price = Column(Float, nullable=True)
    currency = Column(String, nullable=True)
    rating = Column(Float, nullable=True)
    review_count = Column(Integer, nullable=True)
    stock_status = Column(String, nullable=True)
    badges = Column(JSON, nullable=True)
    is_mine = Column(Boolean, nullable=True)
    seller_name = Column(String, nullable=True)
    seller_id = Column(String, nullable=True)
    seller_score = Column(Float, nullable=True)
    orders_label = Column(String, nullable=True)
    favorites = Column(Integer, nullable=True)
    variant_count = Column(Integer, nullable=True)
    delivery_days = Column(Integer, nullable=True)
    raw = Column(JSON, nullable=True)
    scraped_at = Column(DateTime, default=_now)

    product = relationship("Product", back_populates="snapshots")
    run = relationship("ScrapeRun", back_populates="snapshots")


class CustomerContent(Base):
    __tablename__ = "customer_content"

    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    run_id = Column(Integer, ForeignKey("scrape_runs.id"), nullable=False)
    kind = Column(String, nullable=False)
    external_id = Column(String, unique=True, nullable=False)
    rating = Column(Float, nullable=True)
    text = Column(Text, nullable=True)
    answer = Column(Text, nullable=True)
    created_at = Column(String, nullable=True)


class AiAnalysis(Base):
    __tablename__ = "ai_analyses"

    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("scrape_runs.id"), nullable=True)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=True)
    kind = Column(String, nullable=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=_now)

    run = relationship("ScrapeRun", back_populates="analyses")


class TopicExclusion(Base):
    """Konudan gizlenen ürünler (kalıcı silme değil, geri alınabilir)."""

    __tablename__ = "topic_exclusions"
    __table_args__ = (UniqueConstraint("topic_id", "product_id"),)

    id = Column(Integer, primary_key=True)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    created_at = Column(DateTime, default=_now)


class User(Base):
    """Giriş yapabilen kullanıcılar. Şifre değil, şifrenin özeti saklanır (auth.hash_password).
    Demo oturumunun burada kaydı yok; o salt okunur ve auth.py'de tanımlı."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False, default="admin")
    created_at = Column(DateTime, default=_now)


_MIGRATIONS = [
    "ALTER TABLE products ADD COLUMN IF NOT EXISTS image_url VARCHAR",
    "ALTER TABLE products ADD COLUMN IF NOT EXISTS external_id VARCHAR",
    "ALTER TABLE products ADD COLUMN IF NOT EXISTS details JSON",
    "ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS badges JSON",
    "ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS is_mine BOOLEAN",
    "ALTER TABLE ai_analyses ADD COLUMN IF NOT EXISTS kind VARCHAR",
    "ALTER TABLE products ADD COLUMN IF NOT EXISTS category VARCHAR",
    "ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS seller_name VARCHAR",
    "ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS seller_id VARCHAR",
    "ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS seller_score DOUBLE PRECISION",
    "ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS orders_label VARCHAR",
    "ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS favorites INTEGER",
    "ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS variant_count INTEGER",
    "ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS delivery_days INTEGER",
    "ALTER TABLE product_snapshots ADD COLUMN IF NOT EXISTS raw JSON",
    "ALTER TABLE scrape_runs ADD COLUMN IF NOT EXISTS topic_id INTEGER REFERENCES topics(id)",
    "ALTER TABLE ai_analyses ADD COLUMN IF NOT EXISTS topic_id INTEGER REFERENCES topics(id)",
    "ALTER TABLE ai_analyses ALTER COLUMN run_id DROP NOT NULL",
]


def _pending_migrations(conn) -> list[str]:
    """Sadece gerçekten eksik olanlar; her açılışta tabloları gereksiz yere kilitlememek için."""
    cols = {
        (t, c): nullable
        for t, c, nullable in conn.execute(
            text("SELECT table_name, column_name, is_nullable FROM information_schema.columns WHERE table_schema = 'public'")
        )
    }
    pending = []
    for stmt in _MIGRATIONS:
        parts = stmt.split()
        table = parts[2]
        if "ADD COLUMN IF NOT EXISTS" in stmt:
            if (table, parts[8]) not in cols:
                pending.append(stmt)
        elif "DROP NOT NULL" in stmt:
            if cols.get((table, parts[5])) == "NO":
                pending.append(stmt)
        else:
            pending.append(stmt)
    return pending


def _database_url() -> str:
    # Panele yapıştırırken başta/sonda kalan boşluk, satır sonu ya da tırnak adresi bozmasın
    url = (os.environ.get("DATABASE_URL") or "").strip().strip("\"'").strip()
    # Sürücüyü açıkça seç: SQLAlchemy 2.1'de düz "postgresql://" psycopg (v3) arıyor,
    # kurulu olan ise psycopg2. Supabase'in verdiği adres düz "postgresql://" ile gelir.
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg2://" + url[len(prefix):]
    return url


def get_engine():
    global _engine
    if _engine is not None:
        return _engine
    with _engine_lock:
        if _engine is None:
            url = _database_url()
            if not url:
                raise RuntimeError("DATABASE_URL ayarlanmamış (.env dosyasını kontrol et).")
            if url.startswith("sqlite"):
                # Sadece yerel deneme için (Supabase'e bağlanmadan). Boş veritabanında create_all
                # tüm sütunları zaten oluşturur, Postgres'e özel geçişlere gerek kalmaz.
                engine = create_engine(url, connect_args={"check_same_thread": False})
                Base.metadata.create_all(engine)
            else:
                # topic_detail 7 sorguyu paralel atar; havuz bunları kalıcı tutsun ki her istekte yeni bağlantı açılmasın
                engine = create_engine(url, pool_recycle=240, pool_size=8, max_overflow=4)
                Base.metadata.create_all(engine)
                with engine.begin() as conn:
                    for stmt in _pending_migrations(conn):
                        conn.execute(text(stmt))
            _engine = engine
    return _engine


def ping() -> None:
    """Veritabanına bağlanıp SELECT 1 atar; bağlanamazsa hatayı olduğu gibi fırlatır."""
    with get_engine().connect() as conn:
        conn.execute(text("SELECT 1"))


def _marketplace(url: str) -> str | None:
    from urllib.parse import urlparse

    return urlparse(url).netloc or None


def _upsert_product(session: Session, p: dict) -> Product:
    product = session.query(Product).filter_by(source_url=p["url"]).one_or_none()
    if product is None:
        product = Product(source_url=p["url"], marketplace=_marketplace(p["url"]))
        session.add(product)
    for attr in ("name", "brand", "image_url", "external_id", "category"):
        if p.get(attr):
            setattr(product, attr, p[attr])
    if p.get("details"):
        product.details = {**(product.details or {}), **p["details"]}
    session.flush()
    return product


def save_scrape(mode: str, query_params: dict, result, my_url: str | None = None, topic_id: int | None = None) -> int:
    """result: apify_runner.ScrapeResult. Run id döner."""
    my_pid = apify_runner.product_id_from_url(my_url) if my_url else None
    my_canon = apify_runner.canonical_url(my_url) if my_url else None
    with Session(get_engine()) as session:
        run = ScrapeRun(mode=mode, query_params=query_params, topic_id=topic_id)
        session.add(run)
        session.flush()

        by_url: dict[str, Product] = {}
        for p in result.products:
            product = _upsert_product(session, p)
            by_url[p["url"]] = product
            is_mine = bool(my_url) and (
                p["url"] == my_canon or (my_pid is not None and apify_runner.product_id_from_url(p["url"]) == my_pid)
            )
            session.add(
                ProductSnapshot(
                    product_id=product.id,
                    run_id=run.id,
                    price=p.get("price"),
                    currency=p.get("currency"),
                    rating=p.get("rating"),
                    review_count=p.get("review_count"),
                    stock_status=p.get("stock_status"),
                    badges={"labels": p.get("badges") or [], "flags": p.get("flags") or {}},
                    is_mine=is_mine,
                    seller_name=p.get("seller_name"),
                    seller_id=p.get("seller_id"),
                    seller_score=p.get("seller_score"),
                    orders_label=p.get("orders_label"),
                    favorites=p.get("favorites"),
                    variant_count=p.get("variant_count"),
                    delivery_days=p.get("delivery_days"),
                    raw=p.get("raw"),
                )
            )

        existing = {
            e for (e,) in session.query(CustomerContent.external_id).filter(
                CustomerContent.external_id.in_([c["external_id"] for c in result.content] or [""])
            )
        }
        for c in result.content:
            product = by_url.get(c["product_url"])
            if product is None:
                product = session.query(Product).filter_by(source_url=c["product_url"]).one_or_none()
            if product is None or c["external_id"] in existing:
                continue
            existing.add(c["external_id"])
            session.add(
                CustomerContent(
                    product_id=product.id,
                    run_id=run.id,
                    kind=c["kind"],
                    external_id=c["external_id"],
                    rating=c.get("rating"),
                    text=c.get("text"),
                    answer=c.get("answer"),
                    created_at=str(c["created_at"]) if c.get("created_at") else None,
                )
            )

        session.commit()
        return run.id


def find_recent_run(signature: str, hours: int = 6) -> dict | None:
    since = _now() - timedelta(hours=hours)
    with Session(get_engine()) as session:
        runs = (
            session.query(ScrapeRun)
            .filter(ScrapeRun.created_at >= since, ScrapeRun.mode != "deepen")
            .order_by(ScrapeRun.created_at.desc())
            .all()
        )
        for r in runs:
            if (r.query_params or {}).get("signature") == signature:
                return {"id": r.id, "created_at": r.created_at.isoformat(), "topic_id": r.topic_id}
    return None


def _snapshot_dict(s: ProductSnapshot, p: Product) -> dict:
    badges = s.badges or {}
    return {
        "product_id": p.id,
        "url": p.source_url,
        "marketplace": p.marketplace,
        "name": p.name,
        "brand": p.brand,
        "image_url": p.image_url,
        "details": p.details,
        "price": s.price,
        "currency": s.currency,
        "rating": s.rating,
        "review_count": s.review_count,
        "stock_status": s.stock_status,
        "badges": badges.get("labels", []),
        "flags": badges.get("flags", {}),
        "is_mine": bool(s.is_mine),
        "category": p.category,
        "seller_name": s.seller_name,
        "seller_id": s.seller_id,
        "seller_score": s.seller_score,
        "orders_label": s.orders_label,
        "favorites": s.favorites,
        "variant_count": s.variant_count,
        "delivery_days": s.delivery_days,
    }


def get_run(run_id: int) -> dict | None:
    with Session(get_engine()) as session:
        run = session.get(ScrapeRun, run_id)
        if run is None:
            return None
        rows = (
            session.query(ProductSnapshot, Product)
            .options(defer(ProductSnapshot.raw))
            .join(Product, ProductSnapshot.product_id == Product.id)
            .filter(ProductSnapshot.run_id == run_id)
            .order_by(ProductSnapshot.id.asc())
            .all()
        )
        products = [_snapshot_dict(s, p) for s, p in rows]
        product_ids = [p["product_id"] for p in products]

        content = []
        if product_ids:
            for c in (
                session.query(CustomerContent)
                .filter(CustomerContent.product_id.in_(product_ids))
                .order_by(CustomerContent.id.asc())
                .all()
            ):
                content.append(
                    {
                        "product_id": c.product_id,
                        "kind": c.kind,
                        "rating": c.rating,
                        "text": c.text,
                        "answer": c.answer,
                        "created_at": c.created_at,
                    }
                )

        analyses = {}
        for a in (
            session.query(AiAnalysis)
            .filter(AiAnalysis.run_id == run_id)
            .order_by(AiAnalysis.created_at.asc())
            .all()
        ):
            try:
                analyses[a.kind or "market"] = {"data": json.loads(a.content), "created_at": a.created_at.isoformat()}
            except (TypeError, ValueError):
                continue

        return {
            "id": run.id,
            "created_at": run.created_at.isoformat(),
            "mode": run.mode,
            "query_params": run.query_params,
            "products": products,
            "content": content,
            "analyses": analyses,
        }


def get_price_history(product_id: int) -> list[dict]:
    with Session(get_engine()) as session:
        rows = (
            session.query(ProductSnapshot, ScrapeRun)
            .options(defer(ProductSnapshot.raw))
            .join(ScrapeRun, ProductSnapshot.run_id == ScrapeRun.id)
            .filter(ProductSnapshot.product_id == product_id)
            .order_by(ProductSnapshot.scraped_at.asc())
            .all()
        )
        topic_names = {t.id: t.name for t in session.query(Topic).all()}
        return [
            {
                "scraped_at": s.scraped_at.isoformat(),
                "price": s.price,
                "currency": s.currency,
                "rating": s.rating,
                "review_count": s.review_count,
                "seller_name": s.seller_name,
                "seller_id": s.seller_id,
                "stock_status": s.stock_status,
                "source": "derinleştirme" if r.mode == "deepen" else topics_mod.key_for_query(_run_qp(r))["display"],
                "topic": topic_names.get(r.topic_id),
            }
            for s, r in rows
        ]


def previous_run_id(run_id: int) -> int | None:
    """Aynı aramanın (paketlerden bağımsız) bu taramadan önceki son taraması."""
    with Session(get_engine()) as session:
        run = session.get(ScrapeRun, run_id)
        if run is None or run.mode == "deepen":
            return None
        key = apify_runner.scope_key({**(run.query_params or {}), "mode": run.mode})
        older = (
            session.query(ScrapeRun)
            .filter(ScrapeRun.created_at < run.created_at, ScrapeRun.mode != "deepen", ScrapeRun.id != run.id)
            .order_by(ScrapeRun.created_at.desc())
            .all()
        )
        for r in older:
            if bool((r.query_params or {}).get("mock")) != bool((run.query_params or {}).get("mock")):
                continue
            if apify_runner.scope_key({**(r.query_params or {}), "mode": r.mode}) == key:
                return r.id
    return None


def products_with_recent_reviews(product_ids: list[int], days: int = 7) -> set[int]:
    since = _now() - timedelta(days=days)
    with Session(get_engine()) as session:
        rows = (
            session.query(CustomerContent.product_id)
            .join(ScrapeRun, CustomerContent.run_id == ScrapeRun.id)
            .filter(
                CustomerContent.product_id.in_(product_ids or [-1]),
                CustomerContent.kind == "review",
                ScrapeRun.created_at >= since,
            )
            .distinct()
            .all()
        )
        return {r[0] for r in rows}


def list_runs(limit: int = 20) -> list[dict]:
    with Session(get_engine()) as session:
        runs = (
            session.query(ScrapeRun)
            .filter(ScrapeRun.mode != "deepen")
            .order_by(ScrapeRun.created_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {"id": r.id, "created_at": r.created_at.isoformat(), "mode": r.mode, "query_params": r.query_params}
            for r in runs
        ]


def save_analysis(run_id: int, kind: str, data: dict) -> None:
    with Session(get_engine()) as session:
        session.add(AiAnalysis(run_id=run_id, kind=kind, content=json.dumps(data, ensure_ascii=False)))
        session.commit()


def reprocess_from_raw(run_id: int) -> int:
    """Normalizer düzeldiğinde, saklanan ham kayıtlardan alanları yeniden hesaplar. Apify çağrısı yok."""
    updated = 0
    with Session(get_engine()) as session:
        run = session.get(ScrapeRun, run_id)
        if run is None:
            return 0
        qp = run.query_params or {}
        normalize = apify_runner._NORMALIZERS[qp.get("actor_key") or qp.get("actor") or "trendyol"]
        for s in session.query(ProductSnapshot).filter(ProductSnapshot.run_id == run_id, ProductSnapshot.raw.isnot(None)):
            p = normalize(s.raw)
            for attr in ("price", "currency", "rating", "review_count", "stock_status", "seller_name", "seller_id",
                         "seller_score", "orders_label", "favorites", "variant_count", "delivery_days"):
                setattr(s, attr, p.get(attr))
            s.badges = {"labels": p.get("badges") or [], "flags": p.get("flags") or {}}
            product = session.get(Product, s.product_id)
            for attr in ("name", "brand", "image_url", "external_id", "category"):
                if p.get(attr):
                    setattr(product, attr, p[attr])
            if p.get("details"):
                product.details = {**(product.details or {}), **p["details"]}
            updated += 1
        session.commit()
    return updated


def canonicalize_existing_urls() -> dict:
    """Tek seferlik: query string'li eski ürün URL'lerini kanonik hale getirir, kopyaları birleştirir."""
    merged = renamed = 0
    with Session(get_engine()) as session:
        for product in session.query(Product).order_by(Product.id.asc()).all():
            canon = apify_runner.canonical_url(product.source_url)
            if canon == product.source_url:
                continue
            target = session.query(Product).filter_by(source_url=canon).one_or_none()
            if target is None:
                product.source_url = canon
                if not product.external_id:
                    pid = apify_runner.product_id_from_url(canon)
                    if pid:
                        product.external_id = f"{product.marketplace}:{pid}"
                renamed += 1
            else:
                session.query(ProductSnapshot).filter_by(product_id=product.id).update({"product_id": target.id})
                session.query(CustomerContent).filter_by(product_id=product.id).update({"product_id": target.id})
                session.delete(product)
                merged += 1
            session.flush()
        session.commit()
    return {"renamed": renamed, "merged": merged}


# ---------------------------------------------------------------- Konular

def _run_qp(run: ScrapeRun) -> dict:
    return {**(run.query_params or {}), "mode": run.mode}


def _actor_of_qp(qp: dict) -> str:
    return qp.get("actor_key") or qp.get("actor") or "trendyol"


def resolve_topic(qp: dict) -> dict:
    """Tarama öncesi: bu arama hangi konuya ait? Tam eşleşme, türev önerileri ya da yeni konu adı."""
    key = topics_mod.key_for_query(qp)
    with Session(get_engine()) as session:
        exact = session.query(TopicKey).filter_by(key_norm=key["norm"]).one_or_none()
        if exact:
            topic = session.get(Topic, exact.topic_id)
            return {"key": key, "exact": {"id": topic.id, "name": topic.name}, "suggestions": [], "suggested_name": topic.name}
        suggestions = []
        if key["kind"] == "keyword":
            for k in session.query(TopicKey).filter(TopicKey.kind == "keyword").all():
                if topics_mod.is_derivative(key["display"], k.display) and all(s["id"] != k.topic_id for s in suggestions):
                    topic = session.get(Topic, k.topic_id)
                    suggestions.append({"id": topic.id, "name": topic.name, "matched": k.display})
        return {"key": key, "exact": None, "suggestions": suggestions, "suggested_name": topics_mod.display_name(key["display"])}


def _runs_with_key(session: Session, key_norm: str) -> list[ScrapeRun]:
    return [
        r for r in session.query(ScrapeRun).filter(ScrapeRun.mode != "deepen").all()
        if topics_mod.key_for_query(_run_qp(r))["norm"] == key_norm
    ]


def _move_children(session: Session, parent_id: int, topic_id: int) -> None:
    for child in session.query(ScrapeRun).filter(ScrapeRun.mode == "deepen").all():
        if (child.query_params or {}).get("parent_run_id") == parent_id:
            child.topic_id = topic_id


def assign_run_topic(run_id: int, topic_id: int | None = None, new_name: str | None = None) -> int:
    """Taramayı konuya bağlar. Konu verilmezse anahtarın konusu, o da yoksa yeni konu."""
    with Session(get_engine()) as session:
        run = session.get(ScrapeRun, run_id)
        key = topics_mod.key_for_query(_run_qp(run))
        existing = session.query(TopicKey).filter_by(key_norm=key["norm"]).one_or_none()
        if topic_id is None and not new_name and existing:
            topic_id = existing.topic_id
        if topic_id is None:
            topic = Topic(name=(new_name or topics_mod.display_name(key["display"])).strip())
            session.add(topic)
            session.flush()
            topic_id = topic.id
        if existing is None:
            session.add(TopicKey(topic_id=topic_id, key_norm=key["norm"], display=key["display"], kind=key["kind"]))
        elif existing.topic_id != topic_id:
            old = existing.topic_id
            existing.topic_id = topic_id
            for r in _runs_with_key(session, key["norm"]):
                if r.topic_id == old:
                    r.topic_id = topic_id
                    _move_children(session, r.id, topic_id)
        run.topic_id = topic_id
        _move_children(session, run_id, topic_id)
        session.commit()
        _drop_empty_topics(session)
        return topic_id


def _drop_empty_topics(session: Session) -> None:
    for topic in session.query(Topic).all():
        if not session.query(ScrapeRun.id).filter(ScrapeRun.topic_id == topic.id).first():
            session.query(TopicKey).filter_by(topic_id=topic.id).delete()
            session.query(AiAnalysis).filter_by(topic_id=topic.id).delete()
            session.query(TopicExclusion).filter_by(topic_id=topic.id).delete()
            session.delete(topic)
    session.commit()


def list_topics() -> list[dict]:
    with Session(get_engine()) as session:
        runs_by_topic: dict[int, list[ScrapeRun]] = {}
        for r in session.query(ScrapeRun).filter(ScrapeRun.topic_id.isnot(None), ScrapeRun.mode != "deepen").all():
            runs_by_topic.setdefault(r.topic_id, []).append(r)
        keys_by_topic: dict[int, list[str]] = {}
        for k in session.query(TopicKey).all():
            keys_by_topic.setdefault(k.topic_id, []).append(k.display)
        counts = dict(
            session.query(ScrapeRun.topic_id, func.count(distinct(ProductSnapshot.product_id)))
            .join(ProductSnapshot, ProductSnapshot.run_id == ScrapeRun.id)
            .filter(ScrapeRun.topic_id.isnot(None))
            .group_by(ScrapeRun.topic_id)
            .all()
        )
        out = []
        for topic in session.query(Topic).all():
            main = sorted(runs_by_topic.get(topic.id, []), key=lambda r: r.created_at, reverse=True)
            if not main:
                continue
            out.append(
                {
                    "id": topic.id,
                    "name": topic.name,
                    "keys": keys_by_topic.get(topic.id, []),
                    "run_count": len(main),
                    "last_scan": main[0].created_at.isoformat(),
                    "platforms": sorted({_actor_of_qp(r.query_params or {}) for r in main}),
                    "product_count": counts.get(topic.id, 0),
                    "mock": any((r.query_params or {}).get("mock") for r in main),
                }
            )
        out.sort(key=lambda t: t["last_scan"], reverse=True)
        return out


def _topic_queries(topic_id: int) -> dict:
    """Konu sayfasının birbirinden bağımsız sorguları, her biri kendi bağlantısında paralel.
    Supabase'e her gidiş-dönüş 0,1-0,3 sn; sırayla atınca sayfa ~2 sn sürüyordu."""
    topic_runs = select(ScrapeRun.id).where(ScrapeRun.topic_id == topic_id)
    topic_products = select(ProductSnapshot.product_id).where(ProductSnapshot.run_id.in_(topic_runs))
    queries = {
        "topic": lambda s: s.get(Topic, topic_id),
        "keys": lambda s: s.query(TopicKey).filter_by(topic_id=topic_id).all(),
        "runs": lambda s: s.query(ScrapeRun).filter(ScrapeRun.topic_id == topic_id).order_by(ScrapeRun.created_at.asc()).all(),
        "rows": lambda s: (
            s.query(ProductSnapshot, Product)
            .options(defer(ProductSnapshot.raw))
            .join(Product, ProductSnapshot.product_id == Product.id)
            .filter(ProductSnapshot.run_id.in_(topic_runs))
            .order_by(ProductSnapshot.scraped_at.asc(), ProductSnapshot.id.asc())
            .all()
        ),
        "excluded": lambda s: [e.product_id for e in s.query(TopicExclusion).filter(TopicExclusion.topic_id == topic_id).all()],
        "content": lambda s: s.query(CustomerContent).filter(CustomerContent.product_id.in_(topic_products)).order_by(CustomerContent.id).all(),
        "analyses": lambda s: s.query(AiAnalysis).filter(AiAnalysis.topic_id == topic_id).order_by(AiAnalysis.created_at.asc()).all(),
    }

    def run(fn):
        with Session(get_engine()) as s:
            return fn(s)  # oturum kapanınca nesneler ayrılır; yüklü sütunlar okunabilir kalır

    with ThreadPoolExecutor(max_workers=len(queries)) as pool:
        futures = {k: pool.submit(run, fn) for k, fn in queries.items()}
        return {k: f.result() for k, f in futures.items()}


def topic_detail(topic_id: int) -> dict | None:
    """Konudaki tüm taramaların ürünlerini ürün başına en güncel kayıtla birleştirir."""
    q = _topic_queries(topic_id)
    topic = q["topic"]
    if topic is None:
        return None
    runs = q["runs"]
    run_by_id = {r.id: r for r in runs}
    main = [r for r in runs if r.mode != "deepen"]
    by_scope: dict[str, list[int]] = {}
    for r in main:
        by_scope.setdefault(apify_runner.scope_key(_run_qp(r)), []).append(r.id)
    latest_ids = {ids[-1] for ids in by_scope.values()}
    previous_of = {ids[-1]: ids[-2] for ids in by_scope.values() if len(ids) > 1}

    agg: dict[int, dict] = {}
    run_counts: dict[int, int] = {}
    per_run: dict[int, list[tuple]] = {}  # "ne değişti" karşılaştırması için tarama başına kayıtlar
    for snap, prod in q["rows"]:
        run_counts[snap.run_id] = run_counts.get(snap.run_id, 0) + 1
        per_run.setdefault(snap.run_id, []).append((snap, prod))
        a = agg.setdefault(prod.id, {"first": snap.scraped_at, "runs": set(), "series": [], "latest": False, "mine": False})
        a["last"] = (snap, prod)
        if run_by_id[snap.run_id].mode != "deepen":
            a["runs"].add(snap.run_id)
            a.setdefault("first_run", snap.run_id)  # konuya ilk getiren tarama
        if snap.price is not None:
            a["series"].append(snap.price)
        a["latest"] = a["latest"] or snap.run_id in latest_ids
        a["mine"] = a["mine"] or bool(snap.is_mine)
    new_counts: dict[int, int] = {}
    for a in agg.values():
        if "first_run" in a:
            new_counts[a["first_run"]] = new_counts.get(a["first_run"], 0) + 1

    products = []
    for a in agg.values():
        d = _snapshot_dict(*a["last"])
        d.update(
            first_seen=a["first"].isoformat(),
            last_seen=a["last"][0].scraped_at.isoformat(),
            times_seen=len(a["runs"]),
            price_series=a["series"][-12:],
            in_latest=a["latest"],
            is_mine=a["mine"],
        )
        products.append(d)
    products.sort(key=lambda p: (not p["in_latest"], not p["is_mine"], p["first_seen"]))
    excluded_ids = set(q["excluded"])
    excluded = [
        {"product_id": p["product_id"], "name": p["name"], "marketplace": p["marketplace"], "price": p["price"], "currency": p["currency"]}
        for p in products if p["product_id"] in excluded_ids
    ]
    products = [p for p in products if p["product_id"] not in excluded_ids]

    ids = {p["product_id"] for p in products}
    content = [
        {"product_id": c.product_id, "kind": c.kind, "rating": c.rating, "text": c.text, "answer": c.answer, "created_at": c.created_at}
        for c in q["content"] if c.product_id in ids
    ]
    analyses = {}
    for a in q["analyses"]:
        try:
            analyses[a.kind or "market"] = {"data": json.loads(a.content), "created_at": a.created_at.isoformat()}
        except (TypeError, ValueError):
            continue

    return {
        "id": topic.id,
        "name": topic.name,
        "keys": [{"id": k.id, "display": k.display, "kind": k.kind} for k in q["keys"]],
        "runs": [
            {
                "id": r.id,
                "created_at": r.created_at.isoformat(),
                "mode": r.mode,
                "actor": _actor_of_qp(r.query_params or {}),
                "label": topics_mod.key_for_query(_run_qp(r))["display"],
                "product_count": run_counts.get(r.id, 0),
                "new_count": new_counts.get(r.id, 0),
                "timed_out": bool((r.query_params or {}).get("timed_out")),
                "latest": r.id in latest_ids,
                "markets": (r.query_params or {}).get("marketplaces") or [],
                "mock": bool((r.query_params or {}).get("mock")),
            }
            for r in reversed(main)
        ],
        "latest_run_ids": sorted(latest_ids),
        "previous_run_ids": previous_of,
        "products": products,
        "excluded": excluded,
        "content": content,
        "analyses": analyses,
        # sadece sunucu içi (api._topic_changes); istemciye gönderilmez
        "_run_products": {
            rid: [_snapshot_dict(s, p) for s, p in sorted(per_run.get(rid, []), key=lambda sp: sp[0].id)]
            for pair in previous_of.items() for rid in pair
        },
    }


def set_excluded(topic_id: int, product_ids: list[int], excluded: bool) -> int:
    with Session(get_engine()) as session:
        q = session.query(TopicExclusion).filter(TopicExclusion.topic_id == topic_id, TopicExclusion.product_id.in_(product_ids or [-1]))
        if excluded:
            have = {e.product_id for e in q.all()}
            for pid in set(product_ids) - have:
                session.add(TopicExclusion(topic_id=topic_id, product_id=pid))
            changed = len(set(product_ids) - have)
        else:
            changed = q.delete(synchronize_session=False)
        session.commit()
        return changed


def _run_family(session: Session, run: ScrapeRun) -> list[ScrapeRun]:
    """Taramanın kendisi + ona bağlı eski tip derinleştirme taramaları."""
    children = [
        c for c in session.query(ScrapeRun).filter(ScrapeRun.mode == "deepen").all()
        if (c.query_params or {}).get("parent_run_id") == run.id
    ]
    return [run, *children]


def delete_run_preview(run_id: int) -> dict | None:
    with Session(get_engine()) as session:
        run = session.get(ScrapeRun, run_id)
        if run is None or run.mode == "deepen":
            return None
        ids = [r.id for r in _run_family(session, run)]
        product_ids = {s for (s,) in session.query(ProductSnapshot.product_id).filter(ProductSnapshot.run_id.in_(ids))}
        elsewhere = {
            s for (s,) in session.query(ProductSnapshot.product_id)
            .join(ScrapeRun, ProductSnapshot.run_id == ScrapeRun.id)
            .filter(ProductSnapshot.product_id.in_(product_ids or [-1]), ~ProductSnapshot.run_id.in_(ids),
                    ScrapeRun.topic_id == run.topic_id)
        }
        key = topics_mod.key_for_query(_run_qp(run))
        other_runs_with_key = [
            r for r in session.query(ScrapeRun).filter(ScrapeRun.topic_id == run.topic_id, ScrapeRun.mode != "deepen", ScrapeRun.id != run.id).all()
            if topics_mod.key_for_query(_run_qp(r))["norm"] == key["norm"]
        ]
        remaining_runs = session.query(ScrapeRun.id).filter(
            ScrapeRun.topic_id == run.topic_id, ScrapeRun.mode != "deepen", ScrapeRun.id != run.id
        ).count()
        return {
            "run_id": run.id,
            "label": key["display"],
            "actor": _actor_of_qp(run.query_params or {}),
            "created_at": run.created_at.isoformat(),
            "snapshots": session.query(ProductSnapshot.id).filter(ProductSnapshot.run_id.in_(ids)).count(),
            "content": session.query(CustomerContent.id).filter(CustomerContent.run_id.in_(ids)).count(),
            "products_removed_from_topic": len(product_ids - elsewhere),
            "products_kept": len(product_ids & elsewhere),
            "key_removed": not other_runs_with_key,
            "topic_deleted": remaining_runs == 0,
        }


def delete_run(run_id: int) -> dict:
    """Taramayı ve ona ait fiyat kayıtlarını, yorumları, analizleri kalıcı olarak siler.
    Başka hiçbir taramada görülmeyen ürünler de silinir. Konunun AI analizleri yeniden üretilmek üzere silinir."""
    preview = delete_run_preview(run_id)
    if preview is None:
        raise ValueError("Tarama bulunamadı.")
    with Session(get_engine()) as session:
        run = session.get(ScrapeRun, run_id)
        topic_id = run.topic_id
        key_norm = topics_mod.key_for_query(_run_qp(run))["norm"]
        ids = [r.id for r in _run_family(session, run)]
        product_ids = {s for (s,) in session.query(ProductSnapshot.product_id).filter(ProductSnapshot.run_id.in_(ids))}

        session.query(CustomerContent).filter(CustomerContent.run_id.in_(ids)).delete(synchronize_session=False)
        session.query(ProductSnapshot).filter(ProductSnapshot.run_id.in_(ids)).delete(synchronize_session=False)
        session.query(AiAnalysis).filter(AiAnalysis.run_id.in_(ids)).delete(synchronize_session=False)
        if topic_id is not None:
            session.query(AiAnalysis).filter(AiAnalysis.topic_id == topic_id).delete(synchronize_session=False)
        session.query(ScrapeRun).filter(ScrapeRun.id.in_(ids)).delete(synchronize_session=False)
        session.flush()

        still_used = {s for (s,) in session.query(ProductSnapshot.product_id).filter(ProductSnapshot.product_id.in_(product_ids or [-1]))}
        orphans = list(product_ids - still_used)
        if orphans:
            session.query(CustomerContent).filter(CustomerContent.product_id.in_(orphans)).delete(synchronize_session=False)
            session.query(TopicExclusion).filter(TopicExclusion.product_id.in_(orphans)).delete(synchronize_session=False)
            session.query(Product).filter(Product.id.in_(orphans)).delete(synchronize_session=False)
        if preview["key_removed"] and topic_id is not None:
            session.query(TopicKey).filter(TopicKey.topic_id == topic_id, TopicKey.key_norm == key_norm).delete(synchronize_session=False)
        if preview["topic_deleted"] and topic_id is not None:
            session.query(TopicExclusion).filter(TopicExclusion.topic_id == topic_id).delete(synchronize_session=False)
        session.commit()
        _drop_empty_topics(session)
    return {**preview, "products_deleted": len(orphans)}


def save_topic_analysis(topic_id: int, kind: str, data: dict) -> None:
    with Session(get_engine()) as session:
        session.add(AiAnalysis(topic_id=topic_id, kind=kind, content=json.dumps(data, ensure_ascii=False)))
        session.commit()


def rename_topic(topic_id: int, name: str) -> None:
    with Session(get_engine()) as session:
        topic = session.get(Topic, topic_id)
        if topic and name.strip():
            topic.name = name.strip()
            session.commit()


def merge_topics(source_id: int, target_id: int) -> None:
    if source_id == target_id:
        return
    with Session(get_engine()) as session:
        session.query(TopicKey).filter_by(topic_id=source_id).update({"topic_id": target_id})
        session.query(ScrapeRun).filter_by(topic_id=source_id).update({"topic_id": target_id})
        target_hidden = {e.product_id for e in session.query(TopicExclusion).filter_by(topic_id=target_id)}
        for e in session.query(TopicExclusion).filter_by(topic_id=source_id).all():
            if e.product_id in target_hidden:
                session.delete(e)
            else:
                e.topic_id = target_id
        session.query(AiAnalysis).filter_by(topic_id=source_id).delete()
        session.commit()
        _drop_empty_topics(session)


def move_key(key_id: int, target_id: int | None = None, new_name: str | None = None) -> int:
    """Bir aramayı (ve onunla yapılan taramaları) başka konuya ya da yeni konuya taşır."""
    with Session(get_engine()) as session:
        key = session.get(TopicKey, key_id)
        if key is None:
            raise ValueError("Arama bulunamadı.")
        if target_id is None:
            topic = Topic(name=(new_name or topics_mod.display_name(key.display)).strip())
            session.add(topic)
            session.flush()
            target_id = topic.id
        old = key.topic_id
        key.topic_id = target_id
        for r in _runs_with_key(session, key.key_norm):
            if r.topic_id == old:
                r.topic_id = target_id
                _move_children(session, r.id, target_id)
        session.commit()
        _drop_empty_topics(session)
        return target_id


def backfill_topics() -> dict:
    """Konusu olmayan eski taramaları konulara bağlar (tekrar çalıştırılabilir)."""
    with Session(get_engine()) as session:
        pending = [
            r.id for r in session.query(ScrapeRun)
            .filter(ScrapeRun.topic_id.is_(None), ScrapeRun.mode != "deepen")
            .order_by(ScrapeRun.created_at.asc()).all()
        ]
    for run_id in pending:
        assign_run_topic(run_id)
    with Session(get_engine()) as session:
        for child in session.query(ScrapeRun).filter(ScrapeRun.topic_id.is_(None), ScrapeRun.mode == "deepen").all():
            parent = session.get(ScrapeRun, (child.query_params or {}).get("parent_run_id") or -1)
            if parent is not None:
                child.topic_id = parent.topic_id
        session.commit()
    return {"assigned": len(pending)}


# ---------------------------------------------------------------- kullanıcılar

def get_user(username: str) -> dict | None:
    """Kullanıcı adı büyük/küçük harf duyarsız aranır."""
    with Session(get_engine()) as session:
        user = session.scalar(select(User).where(func.lower(User.username) == username.strip().lower()))
        if user is None:
            return None
        return {"id": user.id, "username": user.username, "password_hash": user.password_hash, "role": user.role}


def upsert_user(username: str, password_hash: str, role: str = "admin") -> bool:
    """Kullanıcı yoksa oluşturur (True), varsa şifresini ve rolünü günceller (False)."""
    with Session(get_engine()) as session:
        user = session.scalar(select(User).where(func.lower(User.username) == username.strip().lower()))
        created = user is None
        if created:
            user = User(username=username.strip())
            session.add(user)
        user.password_hash = password_hash
        user.role = role
        session.commit()
        return created
