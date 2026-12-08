"""Sahte Trendyol çıktısıyla aynı aramanın iki taramasını kaydeder. Apify çağrısı yok.
--clean: sadece sahte veriyi siler."""
import random
import sys
from dataclasses import asdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv

load_dotenv(ROOT / ".env")
from sqlalchemy import text

import apify_runner
import db

BRANDS = ["Tarçın", "Xiaomi", "JBL", "Lenovo", "Baseus", "Anker", "Sony", "Philips"]
COLORS = ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#14b8a6", "#64748b"]
MY_URL = "https://www.trendyol.com/benimmarkam/mock-pro-anc-kulaklik-p-999999999?merchantId=5"


def clean():
    with db.get_engine().begin() as c:
        runs = [r[0] for r in c.execute(text("select id from scrape_runs where (query_params->>'mock')::boolean is true"))]
        prods = [r[0] for r in c.execute(text("select id from products where source_url like '%mock-%'"))]
        if runs:
            c.execute(text("delete from ai_analyses where run_id = any(:r)"), {"r": runs})
        c.execute(text("delete from customer_content where run_id = any(:r) or product_id = any(:p)"), {"r": runs, "p": prods})
        c.execute(text("delete from product_snapshots where run_id = any(:r) or product_id = any(:p)"), {"r": runs, "p": prods})
        c.execute(text("delete from scrape_runs where id = any(:r)"), {"r": runs})
        c.execute(text("delete from products where id = any(:p)"), {"p": prods})
    print("silindi: run", runs, "ürün", len(prods))


def img(label, color):
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='300' height='300'><rect width='300' height='300' fill='{color}' rx='24'/>"
           f"<text x='150' y='165' font-size='34' text-anchor='middle' fill='white' font-family='Arial'>{label}</text></svg>")
    return "data:image/svg+xml;utf8," + quote(svg)


def build(day: int):
    random.seed(7)
    raw = []
    for i in range(15):
        if day == 1 and i == 14:
            continue
        if day == 2 and i == 13:
            continue
        b = BRANDS[i % len(BRANDS)]
        price = [299, 449, 519.8, 599, 699, 749, 887, 999, 1240, 1499, 1890, 2299, 349, 1099, 799][i]
        merchant = 1000 + i
        sold_out = i == 9
        if day == 2:
            price = {0: 699, 3: 649, 6: 1990}.get(i, price)
            merchant = 2222 if i == 2 else merchant
            sold_out = i in (9, 5)
        pid = 900000000 + i
        badges = {"simplified": []}
        if i % 3 == 0:
            badges["simplified"].append({"type": "FREE_CARGO", "title": "Kargo Bedava"})
        if i in (1, 4):
            badges["ranking"] = {"type": "BEST_SELLER", "title": "1"}
        raw.append({
            "type": "product", "id": str(pid),
            "url": f"https://www.trendyol.com/{b.lower()}/mock-kulaklik-{i}-p-{pid}?boutiqueId=61&merchantId={merchant}",
            "title": f"{b} Mock Kablosuz Kulaklık Model {i} ANC Bluetooth 5.3",
            "brand": {"name": b},
            "pricing": {"current_price": price, "currency": "TRY"},
            "availability": {"stock": {"is_sold_out": sold_out}},
            "metrics": {"rating": {"average_rating": round(3.4 + (i * 0.37) % 1.4, 2), "total_count": 40 + i * 900 + day * 3},
                        "favorite_count": 100 + i * 5000, "order_count_label": ["100+", "500+", "1000+", "5000+"][i % 4]},
            "media": {"primary_image": img(b, COLORS[i % len(COLORS)])},
            "badges": badges,
            "promotions": {"items": [{"name": "Kupon Fırsatı"}] if i % 4 == 0 else []},
            "category": {"hierarchy": "Elektronik/Kulaklık/Kablosuz Kulaklık"},
            "attributes": {"items": [{"key": {"name": "Bağlantı"}, "value": {"name": "Bluetooth"}}],
                           "variants": [{"item_number": k} for k in range(1 + i % 3)]},
            "seller": {"primary": {"id": merchant, "name": f"{b} Mağaza {merchant}", "score": {"value": 8.5 + (i % 5) / 5}}},
        })
    raw.insert(0, {
        "type": "product", "id": "999999999", "url": MY_URL, "title": "BenimMarkam Pro ANC Kablosuz Kulaklık",
        "brand": {"name": "BenimMarkam"}, "pricing": {"current_price": 1099 if day == 1 else 1049, "currency": "TRY"},
        "availability": {"stock": {"is_sold_out": False}},
        "metrics": {"rating": {"average_rating": 4.1, "total_count": 320 + day * 4}, "favorite_count": 2100, "order_count_label": "100+"},
        "media": {"primary_image": img("Benim", "#f43f5e")}, "badges": {"simplified": []},
        "seller": {"primary": {"id": 5, "name": "BenimMarkam Resmi", "score": {"value": 9.0}}},
    })
    if day == 1:
        low = ["Şarjı çok çabuk bitiyor, 3 saat dayanmadı.", "Sol kulaklık bağlantıyı sürekli koparıyor.",
               "Mikrofon berbat, karşı taraf sesimi duymuyor.", "Kutusu ezik geldi, kargo özensiz."]
        high = ["Ses kalitesi fiyatına göre çok iyi, bas güçlü.", "ANC gerçekten çalışıyor, metroda rahat ettim.",
                "Kulağa tam oturuyor, koşarken düşmüyor.", "Hızlı kargo, sorunsuz eşleşti."]
        for idx, item in enumerate(raw[:4]):
            for k in range(8):
                is_low = k % 3 == 0
                raw.append({"type": "review", "id": f"mock-r-{idx}-{k}", "url": item["url"], "rating": 1 if is_low else 5,
                            "comment": (low if is_low else high)[(idx + k) % 4], "created_at": "2026-09-20"})
            raw.append({"type": "qna", "id": f"mock-q-{idx}", "url": item["url"],
                        "question": {"text": "iPhone ile uyumlu mu?"}, "answer": {"text": "Evet, tüm Bluetooth cihazlarla uyumludur."}})
    return raw


def seed():
    opts = apify_runner.ScrapeOptions(actor_key="trendyol", mode="mine", keyword="mock kulaklık", my_url=MY_URL,
                                      max_results=15, marketplaces=["www.trendyol.com"])
    params = {**asdict(opts), "signature": "MOCK", "mock": True}
    ids = []
    for day in (1, 2):
        result = apify_runner.split_and_normalize("trendyol", build(day))
        ids.append(db.save_scrape("mine", params, result, my_url=MY_URL))
    print("sahte taramalar:", ids)
    return ids


if __name__ == "__main__":
    clean()
    if "--clean" not in sys.argv:
        seed()
