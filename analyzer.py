"""Gemini (ücretsiz katman) ile kıdemli pazarlama stratejisti gözünden analizler.

Sayılar stats.py'de hesaplanır; model sadece yorumlar ve aksiyon önerir.
"""

import json
import os
import time
from typing import Literal

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]

PERSONA = """Sen Türkiye pazar yerlerinde (Trendyol, Hepsiburada, Amazon TR) 12 yıl çalışmış,
yüzlerce satıcıya danışmanlık yapmış kıdemli bir e-ticaret pazarlama stratejistisin.
Kurallar:
- Sana verilen sayıları kullan. Kendin sayı uydurma, hesap yapman gerekirse verilen sayılardan yap.
- Eksik ya da az veri varsa bunu açıkça söyle; örneklem küçükse (20 üründen az) temkinli konuş.
- null değer "bu veri toplanmadı" demektir, sıfır demek değildir. null olan bir alandan sonuç çıkarma.
- Genel geçer tavsiye verme ("kaliteye odaklanın" gibi). Her öneri veriye dayansın,
  somut olsun (TL aralığı, rozet, başlık kelimesi, segment) ve neden işe yarayacağını söylesin.
- Satıcının bakış açısıyla düşün: marj, görünürlük, dönüşüm, yorum/puan, kampanya rozetleri.
- Türkçe, net ve kısa yaz. Sayıları Türkçe biçimde yaz: 1.099 TL, %63,1, 4,2 puan
  (gereksiz ".0" ondalık yazma, TRY yerine TL de)."""


class Aksiyon(BaseModel):
    baslik: str
    neden: str
    beklenen_etki: str
    oncelik: Literal["yuksek", "orta", "dusuk"]


class PazarAnalizi(BaseModel):
    ozet: str
    fiyat_konumlandirma: str
    firsatlar: list[str]
    riskler: list[str]
    rakip_gozlemleri: list[str]
    aksiyonlar: list[Aksiyon]
    veri_uyarisi: str


class FiyatOnerisi(BaseModel):
    onerilen_aralik: str
    gerekce: str


class Konumlandirma(BaseModel):
    ozet: str
    guclu_yonler: list[str]
    zayif_yonler: list[str]
    fiyat_onerisi: FiyatOnerisi
    aksiyonlar: list[Aksiyon]


class Tema(BaseModel):
    tema: str
    siklik: Literal["yuksek", "orta", "dusuk"]
    ornek_alinti: str
    ilgili_urunler: list[str]


class Ozellik(BaseModel):
    ozellik: str
    ornek_alinti: str


class YorumAnalizi(BaseModel):
    ozet: str
    sikayet_temalari: list[Tema]
    ovulen_ozellikler: list[Ozellik]
    firsatlar: list[str]
    ilan_metni_onerileri: list[str]
    urun_gelistirme: list[str]
    benim_urunum_notu: str


class AnalysisError(RuntimeError):
    pass


def _client() -> genai.Client:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise AnalysisError("GEMINI_API_KEY ayarlanmamış (.env dosyasını kontrol et).")
    return genai.Client(api_key=api_key)


def _generate(task: str, payload: dict, schema: type[BaseModel]) -> dict:
    client = _client()
    prompt = f"{task}\n\nVERİ (JSON):\n{json.dumps(payload, ensure_ascii=False, default=str)}"
    config = types.GenerateContentConfig(
        system_instruction=PERSONA,
        response_mime_type="application/json",
        response_schema=schema,
        temperature=0.4,
    )
    last_error = None
    for model in MODELS:
        for attempt in range(2):
            try:
                response = client.models.generate_content(model=model, contents=prompt, config=config)
                if response.parsed is not None:
                    return response.parsed.model_dump()
                return schema.model_validate_json(response.text).model_dump()
            except errors.ServerError as e:
                last_error = e
                time.sleep(2 + attempt * 3)
            except errors.ClientError as e:
                if getattr(e, "code", None) == 429:
                    raise AnalysisError("Gemini ücretsiz kotası şu an dolu. Biraz bekleyip tekrar dene.") from e
                if getattr(e, "code", None) == 404:
                    last_error = e
                    break
                raise AnalysisError(f"Gemini isteği reddedildi: {e}") from e
    raise AnalysisError(f"Gemini şu an yanıt vermiyor, biraz sonra tekrar dene. ({last_error})")


def _compact_products(products: list[dict], limit: int = 60) -> list[dict]:
    rows = []
    for p in products[:limit]:
        flags = [k for k, v in (p.get("flags") or {}).items() if v]
        rows.append(
            {
                "ad": (p.get("name") or "")[:90],
                "marka": p.get("brand"),
                "fiyat": p.get("price"),
                "puan": round(p["rating"], 2) if isinstance(p.get("rating"), (int, float)) else None,
                "yorum_sayisi": p.get("review_count"),
                "stok": p.get("stock_status"),
                "satici": p.get("seller_name") or (f"#{p['seller_id']}" if p.get("seller_id") else None),
                "satici_puani": p.get("seller_score"),
                "siparis_etiketi": p.get("orders_label"),
                "favori": p.get("favorites"),
                "varyant": p.get("variant_count"),
                "rozetler": flags + (p.get("badges") or [])[:4],
                "benim": bool(p.get("is_mine")),
                "platform": p.get("marketplace"),
            }
        )
    return rows


def market_analysis(products: list[dict], market_stats: dict, query: dict, changes: dict | None = None,
                    platform_stats: dict | None = None) -> dict:
    task = (
        "Bu taramadaki pazarı bir satıcıya brifing verir gibi analiz et. "
        "Fiyat bantlarını, marka ve satıcı yoğunluğunu, puan-fiyat ilişkisini, talep sinyallerini "
        "(sipariş etiketi, favori sayısı, yorum sayısı) ve rozet (kargo bedava, çok satan, kupon, indirim) "
        "oranlarını yorumla. Boşluk/fırsat segmentlerini ve 3-6 öncelikli aksiyonu ver. "
        "'onceki_taramadan_degisimler' varsa bunları ayrıca yorumla: kim fiyat kırdı, kim stoktan düştü, "
        "satıcı değişen ürünler ne anlatıyor. Değişiklik yoksa bunu da söyle. "
        "veri_uyarisi alanına örneklem büyüklüğü ve eksik alanlarla ilgili kısa bir not yaz (sorun yoksa boş bırak)."
    )
    if platform_stats:
        task += (" 'platform_karsilastirma' birden fazla pazar yeri içeriyor: platformlar arası fiyat, puan ve "
                 "kampanya farklarını yorumla, hangi platformda rekabetin ve fırsatın nerede olduğunu söyle.")
    payload = {"arama": query, "istatistikler": market_stats, "urunler": _compact_products(products)}
    if platform_stats:
        payload["platform_karsilastirma"] = platform_stats
    if changes:
        payload["onceki_taramadan_degisimler"] = {
            "onceki_tarama": changes.get("previous_created_at") or changes.get("scopes"),
            "ozet": changes.get("counts"),
            "detay": changes.get("items", [])[:30],
        }
    return _generate(task, payload, PazarAnalizi)


def positioning_analysis(products: list[dict], market_stats: dict, position: dict) -> dict:
    task = (
        "'benim' olarak işaretli ürün satıcının kendi ürünü. Rakiplerine göre konumunu değerlendir: "
        "fiyat, puan ve yorum sayısı yüzdeliklerini (0 = en düşük, 100 = en yüksek) ve en yakın "
        "rakiplerle farkı kullan. Güçlü/zayıf yönleri, veriyle desteklenen bir fiyat aralığı önerisini "
        "ve 3-5 aksiyonu ver."
    )
    payload = {"konum": position, "pazar_istatistikleri": market_stats, "urunler": _compact_products(products)}
    return _generate(task, payload, Konumlandirma)


def review_mining(products: list[dict], content: list[dict]) -> dict:
    by_product: dict[int, list[dict]] = {}
    for c in content:
        if c.get("kind") == "review":
            by_product.setdefault(c["product_id"], []).append(c)
    if not by_product:
        raise AnalysisError("Analiz edilecek yorum yok. Önce birkaç ürün seçip yorumlarını çek.")

    payload = []
    for p in products:
        reviews = by_product.get(p["product_id"])
        if not reviews:
            continue
        rated = [r for r in reviews if isinstance(r.get("rating"), (int, float))]
        dist = {str(s): sum(1 for r in rated if round(r["rating"]) == s) for s in range(1, 6)}
        low = [r["text"][:300] for r in rated if r["rating"] <= 2 and r.get("text")][:15]
        high = [r["text"][:300] for r in rated if r["rating"] >= 4 and r.get("text")][:10]
        unrated = [r["text"][:300] for r in reviews if r not in rated and r.get("text")][:10]
        payload.append(
            {
                "urun": (p.get("name") or "")[:90],
                "marka": p.get("brand"),
                "fiyat": p.get("price"),
                "benim": bool(p.get("is_mine")),
                "cekilen_yorum": len(reviews),
                "puan_dagilimi": dist,
                "dusuk_puanli_ornekler": low,
                "yuksek_puanli_ornekler": high,
                "puansiz_ornekler": unrated,
            }
        )
    task = (
        "Müşteri yorumlarından içgörü çıkar. Şikayet temalarını sıklığına göre sırala, her biri için "
        "gerçek bir alıntı ver (yorumlardan birebir, kısaltılmış olabilir). Övülen özellikleri, rakip "
        "zayıflıklarından doğan fırsatları, ilan başlığı/açıklamasında vurgulanacak noktaları ve ürün "
        "geliştirme önerilerini ver. 'benim' ürünü varsa benim_urunum_notu alanında onun yorumlarını "
        "rakiplerle kıyasla, yoksa boş bırak. Yorum sayısı azsa bunu belirt."
    )
    return _generate(task, {"urunler": payload}, YorumAnalizi)
