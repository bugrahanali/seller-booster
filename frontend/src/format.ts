const nf = (digits: number) =>
  new Intl.NumberFormat('tr-TR', { maximumFractionDigits: digits, minimumFractionDigits: 0 })

export function money(value: number | null | undefined, currency?: string | null): string {
  if (value == null) return '—'
  const cur = !currency || currency === 'TRY' || currency === 'TL' ? 'TL' : currency
  return `${nf(value >= 100 ? 0 : 2).format(value)} ${cur}`
}

export function num(value: number | null | undefined, digits = 0): string {
  return value == null ? '—' : nf(digits).format(value)
}

export function compact(value: number | null | undefined): string {
  if (value == null) return '—'
  if (Math.abs(value) < 10000) return nf(0).format(value)
  return new Intl.NumberFormat('tr-TR', { notation: 'compact', maximumFractionDigits: 1 }).format(value)
}

export function usd(value: number): string {
  if (value > 0 && value < 0.01) return `$${value.toFixed(4)}`
  return `$${value < 1 ? value.toFixed(3) : value.toFixed(2)}`
}

export function pct(value: number | null | undefined, signed = false): string {
  if (value == null) return '—'
  const sign = value > 0 && signed ? '+' : value < 0 ? '-' : ''
  return `${sign}%${nf(1).format(Math.abs(value))}`
}

export function dateTime(iso: string): string {
  return new Date(iso.endsWith('Z') || iso.includes('+') ? iso : `${iso}Z`).toLocaleString('tr-TR', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function perThousand(unit: number): string {
  return `$${(unit * 1000).toFixed(2)}/1K`
}

const PLATFORM: Record<string, string> = {
  'www.trendyol.com': 'Trendyol',
  'www.hepsiburada.com': 'Hepsiburada',
  'www.amazon.com.tr': 'Amazon TR',
  'www.n11.com': 'n11',
}

export function platform(host: string | null | undefined): string {
  if (!host) return '—'
  return PLATFORM[host] ?? host.replace(/^www\./, '')
}

const ACTOR_LABEL: Record<string, string> = { trendyol: 'Trendyol', hepsiburada: 'Hepsiburada', generic: 'Genel' }

export function platformKeyLabel(key: string | null | undefined): string {
  if (!key) return 'Tümü'
  return ACTOR_LABEL[key] ?? platform(key)
}

export function relative(iso: string): string {
  const d = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : `${iso}Z`)
  const days = Math.floor((Date.now() - d.getTime()) / 86_400_000)
  if (days <= 0) return 'bugün'
  if (days === 1) return 'dün'
  return `${days} gün önce`
}

export function sellerLabel(name: string | null | undefined, id: string | null | undefined): string | null {
  return name ?? (id ? `Satıcı #${id}` : null)
}

export const PRIORITY_LABEL: Record<string, string> = { yuksek: 'Yüksek', orta: 'Orta', dusuk: 'Düşük' }

export const PRIORITY_CLASS: Record<string, string> = {
  yuksek: 'bg-rose-100 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300',
  orta: 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
  dusuk: 'bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300',
}

export const FLAG_LABEL: Record<string, string> = {
  free_shipping: 'Kargo bedava',
  fast_delivery: 'Hızlı teslimat',
  best_seller: 'Çok satan',
  coupon: 'Kupon',
  discount: 'İndirim',
}
