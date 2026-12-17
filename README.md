# Seller Booster

Pazar yeri istihbaratı aracı. Apify aktörleriyle Trendyol, Hepsiburada ve diğer e-ticaret
sitelerinden ürün verisi çeker, PostgreSQL'de biriktirir (fiyat geçmişi), istatistikleri
Python'da hesaplar ve Gemini ile "kıdemli pazarlama stratejisti" gözünden yorumlatır.

## Mimari

- `api.py` — FastAPI. Taramaları arka planda iş olarak çalıştırır, ön yüz durumu yoklar.
- `apify_runner.py` — aktör seçimi, opsiyonel veri paketleri, maliyet tahmini, çıktıyı ortak
  formata çevirme (kanonik URL, rozetler, yorum/soru-cevap ayrıştırma).
- `stats.py` — medyan, çeyrekler, marka payı, rozet oranları, konumlandırma yüzdelikleri.
  AI sayı hesaplamaz; buradaki sayıları yorumlar.
- `analyzer.py` — Gemini; pazar analizi, konumlandırma, yorum madenciliği (JSON şemalı).
- `db.py` — Supabase Postgres; tablolar ve basit geçişler ilk bağlantıda otomatik.
- `auth.py` — şifre özeti, JWT oturum çerezi, hatalı giriş sınırı.
- `frontend/` — Vite + React + TypeScript + Tailwind + Recharts.

## Aktörler

| Aktör | Kapsam | Temel liste | Detay | Yorum / soru-cevap |
| --- | --- | --- | --- | --- |
| `fatihtahta/trendyol-scraper` | Trendyol | ~$0.99/1K | ~$0.70/1K | ~$0.70/1K |
| `fatihtahta/hepsiburada-scraper` | Hepsiburada | ~$0.99/1K | ~$0.90/1K | ~$0.70/1K |
| `apify/e-commerce-scraping-tool` | çoklu pazar | ~$6/1K (+proxy) | — | yok |

Trendyol/Hepsiburada aktörleri en az 10 ürün ister. Aktör bazen ilk denemede boş dönebilir.

## Veri paketleri (hepsi opsiyonel)

1. **Varsayılan çıktı** (aktörün her zaman verdiği kayıt): isim, marka, kategori, fiyat, puan,
   yorum/favori/sipariş sinyalleri, stok, resim, rozetler, satıcı kimliği, varyantlar.
   Aktörün döndürdüğü ham kayıt da `product_snapshots.raw` içinde saklanır.
2. **Detay / Yorumlar / Soru-cevap**: formdan tek seferde ya da sonradan sadece seçili ürünler
   için ("Seçilileri derinleştir"). İkincisi daha ucuz. Son 7 günde yorumu çekilmiş ürünlerin
   yorumları varsayılan olarak tekrar çekilmez; tekrar çekilenlerde "en yeni" sıralaması kullanılır.
3. **AI analizi**: pazar analizi, "benim ürünüm" varsa konumlandırma, yorum varsa yorum
   madenciliği. Her biri ayrı butonla üretilir.

Formdaki "Paketlerde ne gelir?" her aktör için paketlerin alan listesini gösterir
(Hepsiburada ve Genel aktör için henüz canlı veriyle doğrulanmadı).

## Konular

Arayüz konu merkezli: sol menüde konular, her konu bir isim + ona bağlı aramalar + bunlarla
yapılan tüm taramalar. Konu sayfası, konudaki tüm taramaların ürünlerini **her ürün bir kez,
en güncel haliyle** gösterir (kaç taramada görüldü, mini fiyat trendi, son taramada var mı).

- Yazım farkları otomatik aynı konuya düşer (`iphone17` = `iPhone 17` = `ıphone 17`; `topics.py`).
- Türev aramalarda ("iphone 17 pro") form, mevcut konuya mı eklensin yoksa yeni konu mu açılsın
  diye sorar; seçim yapılmadan tarama başlamaz.
- Aynı kelime Trendyol ve Hepsiburada'da aynı konuda durur: platform sekmeleri ve platform
  karşılaştırma tablosu; AI analizi platform farklarını da yorumlar.
- "Konuyu yenile": konudaki her arama×platform için son seçeneklerle yeniden çeker
  (maliyet önce gösterilir, son 6 saatte çekilenler atlanır).
- Konu ayarları: yeniden adlandır, başka konuyla birleştir, bir aramayı başka konuya taşı / ayır.
- Yanlış tarama: "Tarama geçmişi"nden **silinir** (kalıcı; önce kaç ürün/kayıt gideceği gösterilir;
  başka taramalarda da görülen ürünler kalır).
- Alakasız ürün: seçip **"Konudan çıkar"** (geri alınabilir gizleme; listede, istatistikte ve AI'da yer almaz).
- Fiyat istatistikleri tek para biriminde hesaplanır; farklı para birimli ürünler (örn. amazon.com USD)
  karıştırılmaz ve uyarı gösterilir. Formda Türkiye dışı site seçilince uyarı ve varsa `.com.tr` önerisi çıkar.

## Tekrar eden taramalar

Aynı ürün tekrar gelirse yeni ürün oluşmaz; o ürüne tarihli yeni bir kayıt (fiyat, satıcı, puan,
stok) eklenir. Aynı arama (veri paketlerinden bağımsız) daha önce yapıldıysa "Önceki taramaya
göre ne değişti" paneli fiyatı/satıcısı/stoğu değişen, yeni giren ve listeden düşen ürünleri
gösterir; değişiklik yoksa "değişiklik yok" der. Aynı arama son 6 saatte yapıldıysa kayıtlı
sonuç önerilir.

## Giriş ve roller

- **admin**: `users` tablosunda durur, her şeyi yapar. Oluşturmak ya da şifresini değiştirmek için:
  `venv/Scripts/python scripts/create_admin.py <kullanıcı_adı>` (şifre gizli sorulur, en az 10 karakter,
  veritabanına sadece PBKDF2-SHA256 özeti yazılır).
- **demo**: giriş ekranındaki "Demo olarak gir". Veritabanında kaydı yok; mevcut konuları, grafikleri ve
  AI analizlerini görür. Tarama, AI analizi üretme, silme ve düzenleme kapalı.

Kural tek yerde (`api.py` → `auth_guard`, tüm uç noktalardan önce çalışır): oturum yoksa 401;
GET herkese açık; POST/PATCH/DELETE sadece admin, değilse 403. Yeni eklenen uç nokta da varsayılan olarak korunur.
Oturum HttpOnly + SameSite=Lax çerezde, 7 gün geçerli JWT. Hatalı girişte kullanıcı adı başına
10 dakikada 5 deneme sınırı var.

## Kurulum

```bash
python -m venv venv
venv/Scripts/python -m pip install -r requirements.txt
cp .env.example .env
cd frontend && npm install
```

`.env`: `APIFY_API_TOKEN`, `GEMINI_API_KEY` (Google AI Studio, ücretsiz),
`DATABASE_URL` (Supabase pooler bağlantısı, port 6543 "Transaction pooler" ya da 5432 "Session pooler";
direct connection IPv6 ister). Duraklatılan proje geri getirildikten sonra 5432 bir süre "tenant/user not found"
verebilir, 6543 hemen çalışır.

## Çalıştırma

```bash
venv/Scripts/python -m uvicorn api:app --port 8000
```

```bash
cd frontend && npm run dev
```

Arayüz: http://localhost:5173

Supabase olmadan yerel deneme: `DATABASE_URL=sqlite:///deneme.db` (boş veritabanı, tablolar otomatik açılır).

## Canlıya alma (Render, ücretsiz)

Tek servis: `Dockerfile` önce ön yüzü derler, sonra FastAPI hem `/api` uç noktalarını hem de derlenmiş
React dosyalarını verir. `render.yaml` Blueprint'i servisi ücretsiz planda tanımlar.

1. Render → New → Blueprint → bu GitHub deposu.
2. Sorulan gizli değerleri gir: `DATABASE_URL` (Supabase Transaction pooler, port 6543), `APIFY_API_TOKEN`, `GEMINI_API_KEY`.
   Kurulumdan sonra `https://<servis>.onrender.com/api/health?db=1` veritabanı bağlantısını kontrol eder.
   `JWT_SECRET` Render tarafından üretilir.
3. Yerelden admin oluştur: `venv/Scripts/python scripts/create_admin.py <kullanıcı_adı>`.

Ücretsiz plan 15 dakika istek gelmezse servisi uyutur; sonraki ilk açılış yaklaşık 1 dakika sürer.
Supabase ücretsiz projesi de 7 gün işlem olmazsa duraklar.

## Canlıya almadan önce

- Sohbette paylaşılan Apify token, Gemini key ve Supabase şifresini yenile.
- Gemini ücretsiz katmanında gönderilen veri Google tarafından kullanılabilir; müşteri
  verisiyle çalışmadan önce ücretli katman ya da başka sağlayıcı düşün.
- Kayıt, kullanıcı başına veri ayrımı ve faturalama yok (Faz 3). Şu an tek admin + salt okunur demo var.
