"""Apify aktörlerini opsiyonel veri paketleriyle çalıştırır, çıktıyı ortak formata çevirir.

Ürün formatı: url (kanonik), raw_url, external_id, name, price, currency, brand, rating,
review_count, stock_status, image_url, badges, flags, details.
Müşteri içeriği formatı: kind (review|qna), product_url, external_id, rating, text, answer,
created_at.
"""

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

from apify_client import ApifyClient

ACTORS = {
    "generic": "apify/e-commerce-scraping-tool",
    "trendyol": "fatihtahta/trendyol-scraper",
    "hepsiburada": "fatihtahta/hepsiburada-scraper",
}

ACTOR_LABELS = {
    "generic": "Genel (çoklu pazar)",
    "trendyol": "Trendyol",
    "hepsiburada": "Hepsiburada",
}

ACTOR_SITES = {"trendyol": "www.trendyol.com", "hepsiburada": "www.hepsiburada.com"}

# FREE plan birim fiyatları (USD), aktörlerin Apify fiyat tablosundan, 2026-10-03.
PRICES = {
    "generic": {"product": 0.006, "details": 0.0, "review": None, "qna": None},
    "trendyol": {"product": 0.00099, "details": 0.0007, "review": 0.0007, "qna": 0.0007},
    "hepsiburada": {"product": 0.00099, "details": 0.0009, "review": 0.0007, "qna": 0.0007},
}
GENERIC_EXTRA_NOTE = (
    "Genel aktör korumalı sitelerde ürün başına +$0.0036'ya kadar proxy/tarayıcı ücreti ekleyebilir."
)

PACKAGE_INFO = {
    "trendyol": {
        "verified": True,
        "base": ["Ürün adı, marka, kategori", "Güncel, eski ve indirimli fiyat", "Puan ortalaması ve değerlendirme sayısı",
                 "Favori etiketi (örn. 51K)", "Stok durumu, görseller",
                 "Rozetler: çok satan sırası, hızlı satıcı, hesaplı ürün, son X günün en düşük fiyatı",
                 "Kargo bedava, hızlı teslimat, kupon bilgisi", "Satıcı kimliği (adı Detay ile gelir)"],
        "details": ["Tam açıklama ve tüm görseller", "Ürün özellikleri", "Satıcı adı, puanı ve resmi bilgileri",
                    "Kampanya ve kazanan varyant bilgisi"],
        "reviews": ["Puan, yorum metni, tarih", "Yorumcu ve satıcı bilgisi, yorum görselleri"],
        "qna": ["Müşteri sorusu ve satıcı cevabı"],
    },
    "hepsiburada": {
        "verified": True,
        "base": ["Ürün adı, marka, kategori, SKU, ürün tipi, renk", "Fiyat ve indirim oranı",
                 "Puan ve değerlendirme sayısı", "Satıcı adı, çok satıcılı mı",
                 "Kupon, taksit ve 'avantajlı fiyat' etiketleri", "Renk varyantı sayısı",
                 "Stok, kargoya veriliş günü, Jet teslimat", "Görseller"],
        "details": ["Açıklama ve teknik özellikler", "Varyantlar", "Satıcı ve teslimat detayları", "Yorum özeti"],
        "reviews": ["Puan, yorum metni, tarih"],
        "qna": ["Müşteri sorusu ve satıcı cevabı"],
    },
    "generic": {
        "verified": False,
        "base": ["Ürün adı, marka, fiyat, para birimi", "Görsel, açıklama, URL", "SKU / GTIN gibi kimlikler (varsa)",
                 "Stok ve puan (siteye göre değişir)"],
        "details": ["Siteye özel ek alanlar (ek ücreti aktör tablosunda net değil)"],
        "reviews": [],
        "qna": [],
    },
}

RUN_TIMEOUT_SECS = 60
TR_MIN_LIMIT = 10
MAX_PRODUCTS = 200
MAX_CONTENT_PER_PRODUCT = 50


@dataclass
class ScrapeOptions:
    actor_key: str
    mode: str  # product_urls | listing_url | keyword | mine
    max_results: int = 20
    product_urls: list[str] = field(default_factory=list)
    listing_urls: list[str] = field(default_factory=list)
    keyword: str = ""
    marketplaces: list[str] = field(default_factory=list)
    my_url: str = ""
    include_details: bool = False
    include_reviews: bool = False
    max_reviews: int = 20
    include_qna: bool = False
    max_qna: int = 10


@dataclass
class ScrapeResult:
    products: list[dict]
    content: list[dict]
    timed_out: bool = False


def _client() -> ApifyClient:
    token = os.environ.get("APIFY_API_TOKEN")
    if not token:
        raise RuntimeError("APIFY_API_TOKEN ayarlanmamış (.env dosyasını kontrol et).")
    return ApifyClient(token)


def canonical_url(url: str | None) -> str | None:
    if not url:
        return None
    p = urlparse(url.strip())
    if not p.netloc:
        return url.strip()
    return f"{p.scheme or 'https'}://{p.netloc.lower()}{p.path.rstrip('/')}"


_PRODUCT_ID_PATTERNS = [re.compile(r"-p-(\d+)"), re.compile(r"-p-([A-Z0-9]{8,})", re.I)]


def product_id_from_url(url: str | None) -> str | None:
    if not url:
        return None
    path = urlparse(url).path
    for pat in _PRODUCT_ID_PATTERNS:
        m = pat.search(path)
        if m:
            return m.group(1).upper()
    return None


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, int(value)))


def _clean(urls: list[str]) -> list[str]:
    return [u.strip() for u in urls if u and u.strip()]


def validate(opts: ScrapeOptions) -> ScrapeOptions:
    if opts.actor_key not in ACTORS:
        raise ValueError(f"Bilinmeyen aktör: {opts.actor_key}")
    opts.product_urls = _clean(opts.product_urls)
    opts.listing_urls = _clean(opts.listing_urls)
    opts.keyword = (opts.keyword or "").strip()
    opts.my_url = (opts.my_url or "").strip()
    low = TR_MIN_LIMIT if opts.actor_key != "generic" else 1
    opts.max_results = _clamp(opts.max_results, low, MAX_PRODUCTS)
    opts.max_reviews = _clamp(opts.max_reviews, 1, MAX_CONTENT_PER_PRODUCT)
    opts.max_qna = _clamp(opts.max_qna, 1, MAX_CONTENT_PER_PRODUCT)
    if opts.actor_key == "generic":
        opts.include_reviews = False
        opts.include_qna = False
    if opts.actor_key in ACTOR_SITES:
        opts.marketplaces = [ACTOR_SITES[opts.actor_key]]

    if opts.mode == "product_urls" and not opts.product_urls:
        raise ValueError("En az bir ürün linki gir.")
    if opts.mode == "listing_url" and not opts.listing_urls:
        raise ValueError("En az bir kategori linki gir.")
    if opts.mode == "keyword" and not opts.keyword:
        raise ValueError("Bir arama kelimesi gir.")
    if opts.mode == "mine":
        if not opts.my_url:
            raise ValueError("Kendi ürününün linkini gir.")
        if not opts.keyword and not opts.listing_urls:
            raise ValueError("Rakipleri bulmak için bir arama kelimesi ya da kategori linki gir.")
    if opts.mode not in ("product_urls", "listing_url", "keyword", "mine"):
        raise ValueError(f"Bilinmeyen mod: {opts.mode}")
    if opts.actor_key == "generic" and opts.keyword and not opts.marketplaces:
        raise ValueError("Genel aktörde arama için en az bir marketplace seç.")
    return opts


def scope_key(qp: dict) -> str:
    """Aynı aramayı tanımak için anahtar; veri paketleri ve ürün sayısı hariç."""
    def urls(key):
        return sorted(canonical_url(u) or "" for u in (qp.get(key) or []))

    return json.dumps(
        {
            "actor": qp.get("actor_key") or qp.get("actor"),
            "mode": qp.get("mode"),
            "keyword": (qp.get("keyword") or "").strip().lower(),
            "listing": urls("listing_urls"),
            "products": urls("product_urls"),
            "mine": canonical_url(qp.get("my_url")) or "",
            "markets": sorted(qp.get("marketplaces") or []),
        },
        sort_keys=True,
        ensure_ascii=False,
    )


def estimate_cost(opts: ScrapeOptions) -> dict:
    p = PRICES[opts.actor_key]
    if opts.mode == "product_urls":
        n = len(opts.product_urls)
    else:
        n = opts.max_results + (1 if opts.mode == "mine" else 0)
    lines = [{"label": "Varsayılan çıktı", "qty": n, "unit": p["product"]}]
    if opts.include_details and p["details"]:
        lines.append({"label": "Detay", "qty": n, "unit": p["details"]})
    if opts.include_reviews and p["review"]:
        lines.append({"label": "Yorumlar (en fazla)", "qty": n * opts.max_reviews, "unit": p["review"]})
    if opts.include_qna and p["qna"]:
        lines.append({"label": "Soru-cevap (en fazla)", "qty": n * opts.max_qna, "unit": p["qna"]})
    for line in lines:
        line["subtotal"] = round(line["qty"] * line["unit"], 4)
    total = round(sum(line["subtotal"] for line in lines), 4)
    return {
        "total_usd": total,
        "lines": lines,
        "note": GENERIC_EXTRA_NOTE if opts.actor_key == "generic" else None,
    }


def _run_actor(actor_id: str, run_input: dict) -> tuple[list[dict], bool]:
    """Aktörü en fazla RUN_TIMEOUT_SECS çalıştırır. (kayıtlar, zaman_aşımı) döner.

    Süre dolunca Apify çalışmayı kendisi durdurur (ücret orada kesilir); yine de bitmemişse biz de iptal ederiz.
    O ana kadar kaydedilen (ve ücreti ödenen) kayıtlar atılmaz.
    """
    client = _client()
    run = client.actor(actor_id).start(run_input=run_input, run_timeout=timedelta(seconds=RUN_TIMEOUT_SECS))
    finished = client.run(run.id).wait_for_finish(wait_duration=timedelta(seconds=RUN_TIMEOUT_SECS + 15))
    status = str(getattr(finished, "status", "") or "")
    timed_out = "TIMED" in status or finished is None or status.endswith("RUNNING") or "READY" in status
    if finished is None or status.endswith("RUNNING") or "READY" in status:
        client.run(run.id).abort()
    elif "FAILED" in status or "ABORTED" in status:
        raise RuntimeError(f"Apify çalışması başarısız oldu ({status}).")
    return list(client.dataset(run.default_dataset_id).iterate_items()), timed_out


def _tr_input(opts: ScrapeOptions, start_urls: list[str], queries: list[str]) -> dict:
    run_input: dict = {"limit": opts.max_results}
    if start_urls:
        run_input["startUrls"] = start_urls
    if queries:
        run_input["queries"] = queries
    if opts.actor_key == "trendyol":
        run_input["enrich_data"] = opts.include_details
        run_input["getReviews"] = opts.include_reviews
        run_input["getQna"] = opts.include_qna
        if opts.include_reviews:
            run_input["maxReviews"] = opts.max_reviews
            run_input["reviewSort"] = "newest"
        if opts.include_qna:
            run_input["maxQna"] = opts.max_qna
    else:
        run_input["enrich_data"] = opts.include_details
        run_input["get_reviews"] = opts.include_reviews
        run_input["get_qna"] = opts.include_qna
        if opts.include_reviews:
            run_input["max_reviews"] = opts.max_reviews
            run_input["review_sort"] = "newest"
        if opts.include_qna:
            run_input["max_qna"] = opts.max_qna
    return run_input


def _generic_inputs(opts: ScrapeOptions) -> list[dict]:
    base = {"maxProductResults": opts.max_results, "additionalProperties": opts.include_details}
    inputs = []
    if opts.mode == "product_urls":
        inputs.append({**base, "detailsUrls": [{"url": u} for u in opts.product_urls]})
    if opts.mode == "mine":
        inputs.append({**base, "maxProductResults": 1, "detailsUrls": [{"url": opts.my_url}]})
    if opts.mode in ("listing_url", "mine") and opts.listing_urls:
        inputs.append({**base, "listingUrls": [{"url": u} for u in opts.listing_urls]})
    if opts.mode in ("keyword", "mine") and opts.keyword and not (opts.mode == "mine" and opts.listing_urls):
        inputs.append({**base, "keyword": opts.keyword, "marketplaces": opts.marketplaces})
    return inputs


def run_scrape(opts: ScrapeOptions) -> ScrapeResult:
    opts = validate(opts)
    actor_id = ACTORS[opts.actor_key]

    raw: list[dict] = []
    timed_out = False
    if opts.actor_key == "generic":
        for run_input in _generic_inputs(opts):
            items, t = _run_actor(actor_id, run_input)
            raw.extend(items)
            timed_out = timed_out or t
    else:
        start_urls = list(opts.product_urls)
        if opts.mode == "mine":
            start_urls.insert(0, opts.my_url)
        if opts.mode in ("listing_url", "mine"):
            start_urls.extend(opts.listing_urls)
        queries = [opts.keyword] if opts.keyword and opts.mode in ("keyword", "mine") else []
        raw, timed_out = _run_actor(actor_id, _tr_input(opts, start_urls, queries))

    result = split_and_normalize(opts.actor_key, raw)
    result.timed_out = timed_out
    return result


def split_and_normalize(actor_key: str, raw: list[dict]) -> ScrapeResult:
    products: dict[str, dict] = {}
    content: list[dict] = []
    for item in raw:
        kind = (item.get("type") or item.get("record_type") or "product").lower()
        if kind in ("review", "qna"):
            c = _normalize_content(kind, item)
            if c["product_url"] and (c["text"] or c["rating"] is not None):
                content.append(c)
            continue
        p = _NORMALIZERS[actor_key](item)
        if p["url"] and p["url"] not in products:
            products[p["url"]] = p
    return ScrapeResult(products=list(products.values()), content=content)


def _get(d, *path):
    for key in path:
        if not isinstance(d, dict):
            return None
        d = d.get(key)
    return d


def _text(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, dict):
        for key in ("text", "content", "comment", "body", "value"):
            if isinstance(value.get(key), str):
                return value[key].strip() or None
    return None


def _num(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _merchant_from_url(raw_url: str | None) -> str | None:
    if not raw_url:
        return None
    values = parse_qs(urlparse(raw_url).query).get("merchantId")
    return values[0] if values else None


_HB_TAGS = {"en-avantajli-fiyatlar": "En avantajlı fiyat", "avantajli-fiyatlar": "Avantajlı fiyat"}


def _label_number(label) -> int | None:
    """'51K' → 51000, '1,2M' → 1200000, '850' → 850."""
    if not isinstance(label, str):
        return None
    m = re.match(r"^\s*([\d.,]+)\s*([KkMmBb]?)", label)
    if not m:
        return None
    try:
        value = float(m.group(1).replace(".", "").replace(",", ".") if "," in m.group(1) else m.group(1))
    except ValueError:
        return None
    return int(value * {"k": 1_000, "b": 1_000, "m": 1_000_000}.get(m.group(2).lower(), 1))


def _first(*values):
    return next((v for v in values if v is not None), None)


def _int(value):
    try:
        return int(float(value)) if value is not None else None
    except (TypeError, ValueError):
        return None


def _base_product(raw_url: str | None) -> dict:
    url = canonical_url(raw_url)
    host = urlparse(url).netloc if url else ""
    pid = product_id_from_url(url)
    return {
        "seller_name": None,
        "seller_id": _merchant_from_url(raw_url),
        "seller_score": None,
        "orders_label": None,
        "favorites": None,
        "variant_count": None,
        "category": None,
        "delivery_days": None,
        "raw": None,
        "url": url,
        "raw_url": raw_url,
        "external_id": f"{host}:{pid}" if pid else None,
        "name": None,
        "price": None,
        "currency": None,
        "brand": None,
        "rating": None,
        "review_count": None,
        "stock_status": None,
        "image_url": None,
        "badges": [],
        "flags": {},
        "details": None,
    }


def _badge_hits(badges: list[str]) -> dict:
    joined = " | ".join(badges).lower()
    return {
        "free_shipping": "kargo bedava" in joined or "free_cargo" in joined,
        "best_seller": "çok satan" in joined or "best_seller" in joined,
        "coupon": "kupon" in joined or "coupon" in joined,
        "discount": "indirim" in joined,
    }


def _normalize_generic(item: dict) -> dict:
    p = _base_product(item.get("url"))
    offers = item.get("offers") or {}
    brand = item.get("brand")
    rating = item.get("aggregateRating") or {}
    image = item.get("image")
    p.update(
        name=item.get("name"),
        price=_num(_get(offers, "price")),
        currency=_get(offers, "priceCurrency"),
        brand=brand.get("name") if isinstance(brand, dict) else brand,
        rating=_num(_get(rating, "ratingValue")),
        review_count=_get(rating, "reviewCount"),
        stock_status=item.get("availability") or item.get("stockStatus"),
        image_url=image[0] if isinstance(image, list) and image else image,
    )
    p["flags"] = {}
    seller = item.get("seller")
    p["seller_name"] = seller.get("name") if isinstance(seller, dict) else seller if isinstance(seller, str) else None
    category = item.get("category")
    p["category"] = category if isinstance(category, str) else _get(category, "name")
    details = {k: item.get(k) for k in ("description", "sku", "gtin") if item.get(k)}
    p["details"] = details or None
    p["raw"] = item
    return p


def _normalize_trendyol(item: dict) -> dict:
    p = _base_product(item.get("url"))
    if item.get("id") and p["url"]:
        p["external_id"] = f"{urlparse(p['url']).netloc}:{str(item['id']).upper()}"
    rating = _get(item, "metrics", "rating") or {}
    stock = _get(item, "availability", "stock") or {}
    in_stock = _get(item, "availability", "in_stock")
    if in_stock is None and isinstance(stock, dict) and stock.get("is_sold_out") is not None:
        in_stock = not stock["is_sold_out"]

    badges = []
    ranking = _get(item, "badges", "ranking")
    best_seller = isinstance(ranking, dict) and ranking.get("type") == "BEST_SELLER"
    if best_seller:
        badges.append(f"Çok satan #{ranking['title']}" if ranking.get("title") else "Çok satan")
    named = _get(item, "badges", "badges")
    for b in (named.values() if isinstance(named, dict) else []):
        if isinstance(b, dict) and b.get("title") and b.get("type") != "BEST_SELLER":
            badges.append(str(b["title"]))
    for t in _get(item, "badges", "tags") or []:
        if isinstance(t, dict) and t.get("display_name"):
            badges.append(str(t["display_name"]))
    for b in _get(item, "badges", "simplified") or []:
        if isinstance(b, dict) and (b.get("title") or b.get("type")):
            badges.append(str(b.get("title") or b.get("type")))
    for promo in _get(item, "promotions", "items") or []:
        if isinstance(promo, dict) and promo.get("name"):
            badges.append(str(promo["name"]))
    coupon = bool(_get(item, "promotions", "coupons") or _get(item, "promotions", "has_collectable_coupon"))
    if coupon:
        badges.append("Kupon")

    brand = item.get("brand")
    p.update(
        name=item.get("title") or item.get("name"),
        price=_num(_get(item, "pricing", "current_price")),
        currency=_get(item, "pricing", "currency"),
        brand=brand.get("name") if isinstance(brand, dict) else brand,
        rating=_num(rating.get("average_rating")) if isinstance(rating, dict) else None,
        review_count=(rating.get("comment_count") or rating.get("total_count")) if isinstance(rating, dict) else None,
        stock_status=None if in_stock is None else ("IN_STOCK" if in_stock else "OUT_OF_STOCK"),
        image_url=_get(item, "media", "primary_image") or ((_get(item, "media", "images") or [None])[0]),
        badges=list(dict.fromkeys(badges)),
    )
    hits = _badge_hits(p["badges"])
    price_box = _get(item, "pricing", "price") or {}

    def amount(key):
        v = price_box.get(key) if isinstance(price_box, dict) else None
        return _num(v.get("value") if isinstance(v, dict) else v)

    discounted = _first(amount("discounted_price"), amount("current"))
    original = _first(amount("original_price"), amount("old"), amount("selling_price"))
    fulfillment = item.get("fulfillment") or {}
    p["flags"] = {
        "free_shipping": hits["free_shipping"] or bool(fulfillment.get("free_shipping") or fulfillment.get("free_cargo")),
        "best_seller": best_seller or hits["best_seller"],
        "coupon": coupon or hits["coupon"],
    }
    if fulfillment.get("fast_delivery") is not None:
        p["flags"]["fast_delivery"] = bool(fulfillment["fast_delivery"])
    if discounted is not None and original is not None:
        p["flags"]["discount"] = discounted < original

    attrs = []
    for a in (_get(item, "attributes", "items") or [])[:15]:
        k, v = _get(a, "key", "name"), _get(a, "value", "name")
        if k and v:
            attrs.append(f"{k}: {v}")
    variants = _get(item, "attributes", "variants")
    p.update(
        seller_name=_get(item, "seller", "primary", "name"),
        seller_id=str(_get(item, "seller", "primary", "id") or _get(item, "identifiers", "merchant_id") or p["seller_id"] or "") or None,
        seller_score=_num(_get(item, "seller", "primary", "score", "value")),
        orders_label=_get(item, "metrics", "order_count_label"),
        favorites=_first(_int(_get(item, "metrics", "favorite_count")), _label_number(_get(item, "metrics", "favorite_count_label"))),
        variant_count=len(variants) if isinstance(variants, list) and variants else None,
        category=_get(item, "category", "hierarchy") or _get(item, "category", "name"),
        delivery_days=_int(_get(item, "fulfillment", "delivery_duration") or _get(item, "fulfillment", "shipping_days")),
        raw=item,
    )
    details = {
        "description": _text(item.get("description")) or _text(_get(item, "details", "description")),
        "attributes": attrs or None,
    }
    p["details"] = {k: v for k, v in details.items() if v} or None
    return p


def _normalize_hepsiburada(item: dict) -> dict:
    p = _base_product(item.get("url"))
    if item.get("product_id") and p["url"]:
        p["external_id"] = f"{urlparse(p['url']).netloc}:{str(item['product_id']).upper()}"
    in_stock = _get(item, "availability", "in_stock")
    rating = _first(_get(item, "reviews", "rating"), item.get("rating"))
    if isinstance(rating, dict):
        rating = rating.get("average") or rating.get("value")
    review_count = _first(_get(item, "reviews", "count"), item.get("review_count"))
    discount_rate = _num(_get(item, "pricing", "discount_rate")) or 0
    media = item.get("media") or {}

    badges = []
    raw_badges = (item.get("badges") or []) + (_get(item, "attributes", "merchandising", "badges") or [])
    for b in raw_badges:
        if isinstance(b, str):
            badges.append(b)
        elif isinstance(b, dict):
            label = b.get("text") or b.get("title") or b.get("name") or _HB_TAGS.get(b.get("tag_name") or "")
            if label:
                badges.append(re.sub(r"\s*\d+\s*x\s*[\d.,]+\s*TL", " taksit", str(label)).strip())
    p.update(
        name=item.get("title") or item.get("name"),
        price=_num(_get(item, "pricing", "current_price")),
        currency=_get(item, "pricing", "currency"),
        brand=item.get("brand") if not isinstance(item.get("brand"), dict) else item["brand"].get("name"),
        rating=_num(rating),
        review_count=review_count,
        stock_status=None if in_stock is None else ("IN_STOCK" if in_stock else "OUT_OF_STOCK"),
        image_url=media.get("main_image_url") or ((media.get("image_urls") or [None])[0]),
        badges=badges,
    )
    hits = _badge_hits(p["badges"])
    p["flags"] = {"coupon": hits["coupon"], "discount": discount_rate > 0}
    free = _get(item, "delivery", "shipment_information", "free_shipping")
    if free is not None:
        p["flags"]["free_shipping"] = bool(free)
    variants = item.get("variants")
    summary = _get(item, "attributes", "variant_summary") or {}
    p.update(
        seller_name=_get(item, "merchant", "name"),
        seller_id=str(_get(item, "merchant", "id") or "") or None,
        seller_score=_num(_get(item, "merchant", "rating", "lifetime")),
        variant_count=_int(summary.get("color_variant_count")) or (len(variants) if isinstance(variants, list) and variants else None),
        category=item.get("category") if isinstance(item.get("category"), str) else _get(item, "category", "name"),
        delivery_days=_int(_first(_get(item, "delivery", "shipment_information", "days_to_ship"), _get(item, "delivery", "shipment_day"))),
        raw=item,
    )
    details = {
        "description": _text(item.get("description")),
        "discount_rate": discount_rate or None,
        "product_type": _get(item, "attributes", "classification", "product_type"),
        "color": _get(item, "attributes", "selected_options", "color"),
        "multi_seller": "Evet" if summary.get("is_multi_seller") else None,
        "jet_delivery": "Evet" if _get(item, "delivery", "jet_delivery") else None,
    }
    p["details"] = {k: v for k, v in details.items() if v} or None
    return p


def _normalize_content(kind: str, item: dict) -> dict:
    parent_url = (
        item.get("url")
        or _get(item, "parent_product", "url")
        or _get(item, "product", "url")
        or item.get("product_url")
    )
    if kind == "review":
        text = _text(item.get("comment")) or _text(item.get("review")) or _text(item.get("text")) or _text(item.get("content"))
        answer = None
        rating = _num(item.get("rating") if not isinstance(item.get("rating"), dict) else item["rating"].get("value"))
        ext = item.get("review_id") or item.get("id")
    else:
        text = _text(item.get("question")) or _text(item.get("text"))
        answer = _text(item.get("answer"))
        rating = None
        ext = item.get("qna_id") or item.get("question_id") or item.get("id")
    if not ext:
        ext = hashlib.sha1(f"{parent_url}|{text}|{answer}".encode("utf-8")).hexdigest()[:20]
    return {
        "kind": kind,
        "product_url": canonical_url(parent_url),
        "external_id": f"{kind}:{ext}",
        "rating": rating,
        "text": text,
        "answer": answer,
        "created_at": item.get("created_at") or item.get("date") or _get(item, "question", "created_at"),
    }


_NORMALIZERS = {
    "generic": _normalize_generic,
    "trendyol": _normalize_trendyol,
    "hepsiburada": _normalize_hepsiburada,
}
