"""Pazar istatistikleri ve konumlandırma. Sayıları burada hesaplıyoruz, AI sadece yorumluyor."""

import statistics
from collections import Counter


def _vals(products: list[dict], key: str) -> list[float]:
    return [float(p[key]) for p in products if isinstance(p.get(key), (int, float))]


def _quantile(sorted_vals: list[float], q: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo, hi = int(pos), min(int(pos) + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def _summary(vals: list[float]) -> dict | None:
    if not vals:
        return None
    s = sorted(vals)
    return {
        "count": len(s),
        "min": round(s[0], 2),
        "q1": round(_quantile(s, 0.25), 2),
        "median": round(statistics.median(s), 2),
        "mean": round(statistics.fmean(s), 2),
        "q3": round(_quantile(s, 0.75), 2),
        "max": round(s[-1], 2),
    }


def _rank(vals: list[float]) -> list[float]:
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    ranks = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2
        i = j + 1
    return ranks


def _spearman(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 5:
        return None
    xs, ys = _rank([a for a, _ in pairs]), _rank([b for _, b in pairs])
    try:
        return round(statistics.correlation(xs, ys), 2)
    except statistics.StatisticsError:
        return None


def _price_bins(prices: list[float], bins: int = 8) -> list[dict]:
    if not prices:
        return []
    lo, hi = min(prices), max(prices)
    if lo == hi:
        return [{"from": round(lo, 2), "to": round(hi, 2), "count": len(prices)}]
    width = (hi - lo) / bins
    counts = [0] * bins
    for v in prices:
        counts[min(int((v - lo) / width), bins - 1)] += 1
    return [
        {"from": round(lo + i * width, 2), "to": round(lo + (i + 1) * width, 2), "count": c}
        for i, c in enumerate(counts)
    ]


def norm_currency(value) -> str | None:
    if not value:
        return None
    v = str(value).strip().upper()
    return {"TL": "TRY", "₺": "TRY", "$": "USD", "US$": "USD", "€": "EUR"}.get(v, v)


def market_stats(products: list[dict]) -> dict:
    market = [p for p in products if not p.get("is_mine")] or products
    currencies = Counter(norm_currency(p.get("currency")) for p in market if p.get("currency"))
    dominant = currencies.most_common(1)[0][0] if currencies else None
    # Fiyat istatistikleri tek para biriminde: farklı para birimli ürünler (örn. amazon.com USD) karıştırılmaz.
    priced = [p for p in market if norm_currency(p.get("currency")) in (dominant, None)]
    prices = _vals(priced, "price")

    brands: dict[str, list[dict]] = {}
    for p in market:
        brands.setdefault(p.get("brand") or "Bilinmiyor", []).append(p)
    brand_rows = []
    for name, items in brands.items():
        bp = _vals([p for p in items if norm_currency(p.get("currency")) in (dominant, None)], "price")
        br = _vals(items, "rating")
        brand_rows.append(
            {
                "brand": name,
                "count": len(items),
                "share": round(len(items) / len(market) * 100, 1),
                "avg_price": round(statistics.fmean(bp), 2) if bp else None,
                "avg_rating": round(statistics.fmean(br), 2) if br else None,
            }
        )
    brand_rows.sort(key=lambda r: (-r["count"], r["brand"]))

    def share(flag: str) -> float | None:
        known = [p for p in market if flag in (p.get("flags") or {})]
        if not known:
            return None
        return round(sum(1 for p in known if p["flags"][flag]) / len(known) * 100, 1)

    sellers = Counter(p.get("seller_name") or (f"#{p['seller_id']}" if p.get("seller_id") else None) for p in market)
    sellers.pop(None, None)
    orders = Counter(p.get("orders_label") for p in market if p.get("orders_label"))
    favorites = _vals(market, "favorites")
    stock_known = [p for p in market if p.get("stock_status")]
    return {
        "count": len(market),
        "currency": dominant,
        "other_currency_count": len(market) - len(priced),
        "other_currencies": sorted(c for c in currencies if c != dominant),
        "price": _summary(prices),
        "rating": _summary(_vals(market, "rating")),
        "review_count": _summary(_vals(market, "review_count")),
        "brands": brand_rows[:12],
        "brand_count": len(brands),
        "seller_count": len(sellers) or None,
        "top_sellers": [{"seller": s, "count": c} for s, c in sellers.most_common(5)],
        "orders_labels": dict(orders.most_common()),
        "favorites": _summary(favorites),
        "flags_pct": {f: share(f) for f in ("free_shipping", "fast_delivery", "best_seller", "coupon", "discount")},
        "out_of_stock_pct": (
            round(sum(1 for p in stock_known if p["stock_status"] == "OUT_OF_STOCK") / len(stock_known) * 100, 1)
            if stock_known
            else None
        ),
        "price_rating_corr": _spearman(
            [(p["price"], p["rating"]) for p in priced if isinstance(p.get("price"), (int, float)) and isinstance(p.get("rating"), (int, float))]
        ),
        "price_bins": _price_bins(prices),
    }


def _seller_key(p: dict) -> str | None:
    return p.get("seller_id") or p.get("seller_name")


def compare(current: list[dict], previous: list[dict]) -> dict:
    """İki taramayı ürün bazında karşılaştırır. product_id üzerinden eşleştirir."""
    prev = {p["product_id"]: p for p in previous}
    cur = {p["product_id"]: p for p in current}
    items, per_product = [], {}
    unchanged = 0

    for pid, p in cur.items():
        old = prev.get(pid)
        if old is None:
            items.append({"product_id": pid, "name": p.get("name"), "type": "new", "price": p.get("price")})
            per_product[pid] = {"new": True}
            continue
        changes = {}
        if isinstance(p.get("price"), (int, float)) and isinstance(old.get("price"), (int, float)) and p["price"] != old["price"]:
            changes["price"] = {
                "old": old["price"],
                "new": p["price"],
                "pct": round((p["price"] - old["price"]) / old["price"] * 100, 1) if old["price"] else None,
            }
        if _seller_key(p) and _seller_key(old) and _seller_key(p) != _seller_key(old):
            changes["seller"] = {"old": old.get("seller_name") or old.get("seller_id"), "new": p.get("seller_name") or p.get("seller_id")}
        if p.get("stock_status") and old.get("stock_status") and p["stock_status"] != old["stock_status"]:
            changes["stock"] = {"old": old["stock_status"], "new": p["stock_status"]}
        if isinstance(p.get("review_count"), (int, float)) and isinstance(old.get("review_count"), (int, float)):
            delta = p["review_count"] - old["review_count"]
            if delta:
                changes["reviews"] = {"delta": delta}
        if isinstance(p.get("rating"), (int, float)) and isinstance(old.get("rating"), (int, float)):
            delta = round(p["rating"] - old["rating"], 2)
            if abs(delta) >= 0.05:
                changes["rating"] = {"old": old["rating"], "new": p["rating"], "delta": delta}

        major = {k: v for k, v in changes.items() if k in ("price", "seller", "stock")}
        if major:
            items.append({"product_id": pid, "name": p.get("name"), "type": "changed", **major})
        else:
            unchanged += 1
        per_product[pid] = changes

    dropped = [
        {"product_id": pid, "name": p.get("name"), "type": "dropped", "price": p.get("price")}
        for pid, p in prev.items()
        if pid not in cur
    ]
    order = {"changed": 0, "new": 1, "dropped": 2}
    items.sort(key=lambda i: (order[i["type"]], -abs((i.get("price") or {}).get("pct") or 0) if isinstance(i.get("price"), dict) else 0))
    return {
        "counts": {
            "price": sum(1 for i in items if isinstance(i.get("price"), dict)),
            "seller": sum(1 for i in items if "seller" in i),
            "stock": sum(1 for i in items if "stock" in i),
            "new": sum(1 for i in items if i["type"] == "new"),
            "dropped": len(dropped),
            "unchanged": unchanged,
        },
        "items": items + dropped,
        "per_product": per_product,
    }


def _percentile(value, others: list[float]) -> float | None:
    if value is None or not others:
        return None
    below = sum(1 for o in others if o < value)
    equal = sum(1 for o in others if o == value)
    return round((below + 0.5 * equal) / len(others) * 100, 1)


def positioning(products: list[dict]) -> dict | None:
    mine = next((p for p in products if p.get("is_mine")), None)
    if mine is None:
        return None
    rivals = [p for p in products if not p.get("is_mine")]
    my_cur = norm_currency(mine.get("currency"))
    same_cur = [p for p in rivals if norm_currency(p.get("currency")) in (my_cur, None)]
    prices = _vals(same_cur, "price")
    median_price = statistics.median(prices) if prices else None

    nearest = []
    if isinstance(mine.get("price"), (int, float)):
        priced = [p for p in same_cur if isinstance(p.get("price"), (int, float))]
        priced.sort(key=lambda p: abs(p["price"] - mine["price"]))
        for p in priced[:3]:
            diff = p["price"] - mine["price"]
            nearest.append(
                {
                    "product_id": p.get("product_id"),
                    "name": p.get("name"),
                    "brand": p.get("brand"),
                    "price": p["price"],
                    "rating": p.get("rating"),
                    "review_count": p.get("review_count"),
                    "diff": round(diff, 2),
                    "diff_pct": round(diff / mine["price"] * 100, 1) if mine["price"] else None,
                }
            )

    return {
        "mine": {k: mine.get(k) for k in ("product_id", "name", "brand", "price", "currency", "rating", "review_count", "flags")},
        "rival_count": len(rivals),
        "price_percentile": _percentile(mine.get("price"), prices),
        "rating_percentile": _percentile(mine.get("rating"), _vals(rivals, "rating")),
        "review_percentile": _percentile(mine.get("review_count"), _vals(rivals, "review_count")),
        "price_vs_median_pct": (
            round((mine["price"] - median_price) / median_price * 100, 1)
            if median_price and isinstance(mine.get("price"), (int, float))
            else None
        ),
        "market_median_price": round(median_price, 2) if median_price else None,
        "nearest": nearest,
    }
