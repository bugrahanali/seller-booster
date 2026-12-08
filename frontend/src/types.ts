export type ActorKey = 'generic' | 'trendyol' | 'hepsiburada'
export type Mode = 'keyword' | 'listing_url' | 'product_urls' | 'mine'
export type Priority = 'yuksek' | 'orta' | 'dusuk'

export interface ActorMeta {
  key: ActorKey
  label: string
  site: string | null
  prices: { product: number; details: number; review: number | null; qna: number | null }
  min_results: number
  supports_reviews: boolean
  packages: {
    verified: boolean
    base: string[]
    details: string[]
    reviews: string[]
    qna: string[]
  }
}

export interface Meta {
  actors: ActorMeta[]
  marketplaces: string[]
  max_results: number
  max_content: number
  run_timeout_secs: number
}

export interface ScrapeForm {
  actor_key: ActorKey
  mode: Mode
  max_results: number
  product_urls: string[]
  listing_urls: string[]
  keyword: string
  marketplaces: string[]
  my_url: string
  include_details: boolean
  include_reviews: boolean
  max_reviews: number
  include_qna: boolean
  max_qna: number
}

export interface Estimate {
  total_usd: number
  lines: { label: string; qty: number; unit: number; subtotal: number }[]
  note: string | null
  skipped?: number
  nothing_to_do?: boolean
  searches?: string[]
}

export interface Flags {
  free_shipping?: boolean
  best_seller?: boolean
  coupon?: boolean
  discount?: boolean
}

export interface Product {
  product_id: number
  url: string
  marketplace: string | null
  name: string | null
  brand: string | null
  image_url: string | null
  details: Record<string, unknown> | null
  price: number | null
  currency: string | null
  rating: number | null
  review_count: number | null
  stock_status: string | null
  badges: string[]
  flags: Flags
  is_mine: boolean
  category: string | null
  seller_name: string | null
  seller_id: string | null
  seller_score: number | null
  orders_label: string | null
  favorites: number | null
  variant_count: number | null
  delivery_days: number | null
}

export interface ProductChange {
  new?: boolean
  price?: { old: number; new: number; pct: number | null }
  seller?: { old: string; new: string }
  stock?: { old: string; new: string }
  reviews?: { delta: number }
  rating?: { old: number; new: number; delta: number }
}

export interface ChangeItem {
  product_id: number
  name: string | null
  type: 'changed' | 'new' | 'dropped'
  price?: number | { old: number; new: number; pct: number | null }
  seller?: { old: string; new: string }
  stock?: { old: string; new: string }
}

export interface Changes {
  scopes: { label: string; actor: string; latest_at: string; previous_at: string }[]
  counts: { price: number; seller: number; stock: number; new: number; dropped: number; unchanged: number }
  items: ChangeItem[]
  per_product: Record<string, ProductChange>
}

export interface Content {
  product_id: number
  kind: 'review' | 'qna'
  rating: number | null
  text: string | null
  answer: string | null
  created_at: string | null
}

export interface Summary {
  count: number
  min: number
  q1: number
  median: number
  mean: number
  q3: number
  max: number
}

export interface MarketStats {
  count: number
  currency: string | null
  other_currency_count?: number
  other_currencies?: string[]
  price: Summary | null
  rating: Summary | null
  review_count: Summary | null
  brands: { brand: string; count: number; share: number; avg_price: number | null; avg_rating: number | null }[]
  brand_count: number
  seller_count: number | null
  top_sellers: { seller: string; count: number }[]
  orders_labels: Record<string, number>
  flags_pct: Partial<Record<'free_shipping' | 'fast_delivery' | 'best_seller' | 'coupon' | 'discount', number | null>>
  out_of_stock_pct: number | null
  price_rating_corr: number | null
  price_bins: { from: number; to: number; count: number }[]
}

export interface Positioning {
  mine: Pick<Product, 'product_id' | 'name' | 'brand' | 'price' | 'currency' | 'rating' | 'review_count' | 'flags'>
  rival_count: number
  price_percentile: number | null
  rating_percentile: number | null
  review_percentile: number | null
  price_vs_median_pct: number | null
  market_median_price: number | null
  nearest: {
    product_id: number
    name: string | null
    brand: string | null
    price: number
    rating: number | null
    review_count: number | null
    diff: number
    diff_pct: number | null
  }[]
}

export interface Action {
  baslik: string
  neden: string
  beklenen_etki: string
  oncelik: Priority
}

export interface MarketAnalysis {
  ozet: string
  fiyat_konumlandirma: string
  firsatlar: string[]
  riskler: string[]
  rakip_gozlemleri: string[]
  aksiyonlar: Action[]
  veri_uyarisi: string
}

export interface PositioningAnalysis {
  ozet: string
  guclu_yonler: string[]
  zayif_yonler: string[]
  fiyat_onerisi: { onerilen_aralik: string; gerekce: string }
  aksiyonlar: Action[]
}

export interface ReviewAnalysis {
  ozet: string
  sikayet_temalari: { tema: string; siklik: Priority; ornek_alinti: string; ilgili_urunler: string[] }[]
  ovulen_ozellikler: { ozellik: string; ornek_alinti: string }[]
  firsatlar: string[]
  ilan_metni_onerileri: string[]
  urun_gelistirme: string[]
  benim_urunum_notu: string
}

export type AnalysisKind = 'market' | 'positioning' | 'reviews'

export type Analyses = Partial<{
  market: { data: MarketAnalysis; created_at: string }
  positioning: { data: PositioningAnalysis; created_at: string }
  reviews: { data: ReviewAnalysis; created_at: string }
}>

export interface TopicProduct extends Product {
  first_seen: string
  last_seen: string
  times_seen: number
  price_series: number[]
  in_latest: boolean
}

export interface TopicSummary {
  id: number
  name: string
  keys: string[]
  run_count: number
  last_scan: string
  platforms: string[]
  product_count: number
  mock: boolean
}

export interface TopicRun {
  id: number
  created_at: string
  mode: string
  actor: string
  label: string
  product_count: number
  new_count: number
  timed_out: boolean
  latest: boolean
  mock: boolean
  markets?: string[]
}

export interface PlatformStat {
  count: number
  currency: string | null
  price: Summary | null
  rating: Summary | null
  review_count: Summary | null
  flags_pct: MarketStats['flags_pct']
  brand_count: number
  seller_count: number | null
}

export interface TopicDetail {
  id: number
  name: string
  keys: { id: number; display: string; kind: string }[]
  runs: TopicRun[]
  latest_run_ids: number[]
  products: TopicProduct[]
  excluded: { product_id: number; name: string | null; marketplace: string | null; price: number | null; currency: string | null }[]
  content: Content[]
  analyses: Analyses
  platforms: { key: string; count: number }[]
  platform: string | null
  stats: MarketStats | null
  platform_stats: Record<string, PlatformStat>
  positioning: Positioning | null
  changes: Changes | null
}

export interface TopicResolution {
  key: { norm: string; display: string; kind: string }
  exact: { id: number; name: string } | null
  suggestions: { id: number; name: string; matched: string }[]
  suggested_name: string
}

export type TopicChoice = { topic_id: number } | { new_topic_name: string }

export interface Job {
  id: string
  kind: 'scrape' | 'deepen' | 'refresh'
  status: 'running' | 'done' | 'error' | 'empty'
  message: string
  run_id: number | null
  topic_id: number | null
  error: string | null
  analysis_error: string | null
  timeout_note?: string | null
  result_count: number | null
  elapsed?: number
}

export interface DeepenOptions {
  include_details: boolean
  include_reviews: boolean
  max_reviews: number
  include_qna: boolean
  max_qna: number
  skip_recent_reviews: boolean
}

export interface DeletePreview {
  run_id: number
  label: string
  actor: string
  created_at: string
  snapshots: number
  content: number
  products_removed_from_topic: number
  products_kept: number
  key_removed: boolean
  topic_deleted: boolean
}
