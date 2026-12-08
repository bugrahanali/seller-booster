import { compact, FLAG_LABEL, money, num, pct } from '../format'
import type { MarketStats, Positioning } from '../types'

export function Metrics({ stats }: { stats: MarketStats }) {
  const cur = stats.currency
  const flags = Object.entries(stats.flags_pct).filter(([, v]) => v != null) as [string, number][]
  return (
    <section className="space-y-3">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
        <Stat label="Ürün" value={num(stats.count)}
          sub={`${stats.brand_count} marka${stats.seller_count ? ` · ${stats.seller_count} satıcı` : ''}`} />
        <Stat label="Medyan fiyat" value={money(stats.price?.median, cur)} sub={`ort. ${money(stats.price?.mean, cur)}`} />
        <Stat label="Fiyat aralığı" value={`${money(stats.price?.min, cur)}`} sub={`→ ${money(stats.price?.max, cur)}`} />
        <Stat label="Ana bant (%50)" value={money(stats.price?.q1, cur)} sub={`→ ${money(stats.price?.q3, cur)}`} />
        <Stat label="Ortalama puan" value={num(stats.rating?.mean, 2)} sub={`medyan ${num(stats.rating?.median, 2)}`} />
        <Stat label="Medyan yorum" value={compact(stats.review_count?.median)} sub={`toplam ${compact(stats.review_count ? stats.review_count.mean * stats.review_count.count : null)}`} />
      </div>
      {!!stats.other_currency_count && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:bg-amber-500/10 dark:text-amber-300">
          {stats.other_currency_count} ürün farklı para biriminde ({stats.other_currencies?.join(', ')}); fiyat istatistiklerine
          karıştırılmadı. Bunlar yanlış bir taramadan geldiyse tarama geçmişinden silebilir ya da ürünleri konudan çıkarabilirsin.
        </p>
      )}
      {(flags.length > 0 || stats.out_of_stock_pct != null) && (
        <div className="flex flex-wrap gap-2 text-xs">
          {flags.map(([k, v]) => (
            <span key={k} className="chip bg-white py-1 text-zinc-700 ring-1 ring-zinc-200 dark:bg-zinc-900 dark:text-zinc-300 dark:ring-zinc-800">
              {FLAG_LABEL[k]}: <b className="ml-1">{pct(v)}</b>
            </span>
          ))}
          {stats.out_of_stock_pct != null && (
            <span className="chip bg-white py-1 text-zinc-700 ring-1 ring-zinc-200 dark:bg-zinc-900 dark:text-zinc-300 dark:ring-zinc-800">
              Stokta yok: <b className="ml-1">{pct(stats.out_of_stock_pct)}</b>
            </span>
          )}
        </div>
      )}
    </section>
  )
}

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="card px-4 py-3">
      <p className="text-[11px] font-medium text-zinc-500">{label}</p>
      <p className="mt-0.5 truncate text-lg font-semibold">{value}</p>
      {sub && <p className="truncate text-[11px] text-zinc-500">{sub}</p>}
    </div>
  )
}

export function PositionCard({ pos, currency }: { pos: Positioning; currency: string | null }) {
  const bars: { label: string; value: number | null; hint: string }[] = [
    { label: 'Fiyat', value: pos.price_percentile, hint: 'yüksek = pahalı' },
    { label: 'Puan', value: pos.rating_percentile, hint: 'yüksek = iyi' },
    { label: 'Yorum sayısı', value: pos.review_percentile, hint: 'yüksek = çok' },
  ]
  return (
    <section className="card border-indigo-300 p-5 dark:border-indigo-500/40">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600 dark:text-indigo-400">Konumun</p>
          <h3 className="mt-0.5 font-semibold">{pos.mine.name ?? 'Senin ürünün'}</h3>
          <p className="text-sm text-zinc-500">
            {money(pos.mine.price, currency)} · puan {num(pos.mine.rating, 2)} · {compact(pos.mine.review_count)} yorum · {pos.rival_count} rakip
          </p>
        </div>
        <div className="text-right">
          <p className="text-[11px] text-zinc-500">Pazar medyanına göre</p>
          <p className={`text-xl font-semibold ${pos.price_vs_median_pct != null && pos.price_vs_median_pct > 0 ? 'text-rose-600' : 'text-emerald-600'}`}>
            {pct(pos.price_vs_median_pct, true)}
          </p>
          <p className="text-[11px] text-zinc-500">medyan {money(pos.market_median_price, currency)}</p>
        </div>
      </div>
      <div className="mt-4 grid gap-3 md:grid-cols-3">
        {bars.map((b) => (
          <div key={b.label}>
            <div className="mb-1 flex justify-between text-xs">
              <span className="font-medium">{b.label}</span>
              <span className="text-zinc-500">{b.value == null ? 'veri yok' : `rakiplerin %${num(b.value)}'inden yüksek`}</span>
            </div>
            <div className="relative h-2 rounded-full bg-zinc-200 dark:bg-zinc-800">
              {b.value != null && (
                <div className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-indigo-600 dark:border-zinc-900"
                  style={{ left: `${b.value}%` }} />
              )}
            </div>
            <p className="mt-0.5 text-[10px] text-zinc-400">{b.hint}</p>
          </div>
        ))}
      </div>
      {pos.nearest.length > 0 && (
        <div className="mt-4">
          <p className="mb-1.5 text-xs font-semibold text-zinc-500">Fiyatça en yakın rakipler</p>
          <div className="grid gap-2 md:grid-cols-3">
            {pos.nearest.map((n) => (
              <div key={n.product_id} className="rounded-lg border border-zinc-200 px-3 py-2 text-sm dark:border-zinc-800">
                <p className="truncate font-medium" title={n.name ?? ''}>{n.name}</p>
                <p className="text-xs text-zinc-500">
                  {money(n.price, currency)}{' '}
                  <span className="text-zinc-400">({pct(n.diff_pct, true)} senden)</span> · puan {num(n.rating, 2)}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  )
}
