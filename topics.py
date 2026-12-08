"""Konu anahtarları: benzer aramaları tanımak için normalize ve türev kontrolü."""

import re
from urllib.parse import urlparse

import apify_runner

_FOLD = str.maketrans({"ı": "i", "ş": "s", "ğ": "g", "ü": "u", "ö": "o", "ç": "c", "â": "a", "î": "i", "û": "u"})


def fold(text: str) -> str:
    return (text or "").replace("İ", "i").replace("I", "ı").lower().translate(_FOLD)


def tokens(text: str) -> list[str]:
    """'iPhone17 Pro' → ['iphone', '17', 'pro']. Harf-rakam geçişleri ayrı belirteç sayılır."""
    out = []
    for word in re.split(r"[^a-z0-9]+", fold(text)):
        out.extend(t for t in re.findall(r"[a-z]+|[0-9]+", word) if t)
    return out


def keyword_key(text: str) -> str:
    """Sıra ve yazım farkından bağımsız anahtar: 'iPhone 17' = 'iphone17' = '17 ıphone'."""
    return " ".join(sorted(tokens(text)))


def is_derivative(candidate: str, base: str) -> bool:
    """candidate, base'in türevi mi? ('iphone 17 pro' ⊃ 'iphone 17'). Aynıysa False."""
    a, b = set(tokens(candidate)), set(tokens(base))
    if not a or not b or a == b:
        return False
    if len("".join(b)) < 3 and len(b) == 1:
        return False
    return b < a or a < b


def _slug(url: str) -> str:
    path = urlparse(apify_runner.canonical_url(url) or "").path.strip("/")
    last = path.split("/")[-1] if path else url
    last = re.sub(r"-(c|p|x-c)?-?[a-z]?\d+$", "", last)
    return last.replace("-", " ").strip() or url


def key_for_query(qp: dict) -> dict:
    """Bir taramanın konu anahtarı: {norm, display, kind}."""
    mode = qp.get("mode")
    if qp.get("keyword") and mode in ("keyword", "mine", None):
        return {"norm": "kw:" + keyword_key(qp["keyword"]), "display": qp["keyword"].strip(), "kind": "keyword"}
    if qp.get("listing_urls"):
        url = qp["listing_urls"][0]
        return {"norm": "url:" + (apify_runner.canonical_url(url) or url), "display": _slug(url), "kind": "listing"}
    if qp.get("product_urls"):
        urls = sorted(apify_runner.canonical_url(u) or u for u in qp["product_urls"])
        return {"norm": "prod:" + "|".join(urls)[:500], "display": _slug(urls[0]), "kind": "product"}
    if qp.get("my_url"):
        return {"norm": "mine:" + (apify_runner.canonical_url(qp["my_url"]) or ""), "display": _slug(qp["my_url"]), "kind": "mine"}
    return {"norm": "other", "display": "Diğer", "kind": "other"}


def display_name(text: str) -> str:
    return (text or "").strip() or "Yeni konu"
