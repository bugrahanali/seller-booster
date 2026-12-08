import { compact, FLAG_LABEL, money, num, pct, platformKeyLabel } from '../format'
import type { PlatformStat } from '../types'

type Stats = Record<string, PlatformStat>

export function PlatformCompare({ stats }: { stats: Stats }) {
  const keys = Object.keys(stats)
  if (keys.length < 2) return null
  const flagKeys = (['coupon', 'free_shipping', 'fast_delivery', 'best_seller', 'discount'] as const).filter((f) =>
    keys.some((k) => stats[k].flags_pct?.[f] != null),
  )
  const medians = keys.map((k) => stats[k].price?.median).filter((v): v is number => v != null)
  const cheapest = medians.length ? Math.min(...medians) : null

  return (
    <section className="card overflow-x-auto p-5">
      <h2 className="mb-3 text-sm font-semibold">Platform karşılaştırması</h2>
      <table className="w-full min-w-[520px] text-left text-sm">
        <thead className="text-xs text-zinc-500">
          <tr>
            <th className="pb-2 font-medium" />
            {keys.map((k) => <th key={k} className="pb-2 font-medium">{platformKeyLabel(k)}</th>)}
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
          <Row label="Ürün" stats={stats} get={(s) => num(s.count)} />
          <Row label="Medyan fiyat" stats={stats} get={(s) => money(s.price?.median, s.currency)}
            highlight={(s) => cheapest != null && s.price?.median === cheapest} />
          <Row label="Fiyat aralığı" stats={stats} get={(s) => `${money(s.price?.min, s.currency)} – ${money(s.price?.max, s.currency)}`} />
          <Row label="Ortalama puan" stats={stats} get={(s) => num(s.rating?.mean, 2)} />
          <Row label="Medyan yorum" stats={stats} get={(s) => compact(s.review_count?.median)} />
          <Row label="Satıcı sayısı" stats={stats} get={(s) => num(s.seller_count)} />
          {flagKeys.map((f) => (
            <Row key={f} label={FLAG_LABEL[f]} stats={stats}
              get={(s) => (s.flags_pct?.[f] == null ? 'bilinmiyor' : pct(s.flags_pct[f]))} />
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-[11px] text-zinc-500">
        Not: Aynı modelin iki platformdaki eşleşmesi henüz yapılmıyor; karşılaştırma platformların genel dağılımıdır.
      </p>
    </section>
  )
}

function Row({ label, stats, get, highlight }: {
  label: string
  stats: Stats
  get: (s: PlatformStat) => string
  highlight?: (s: PlatformStat) => boolean
}) {
  return (
    <tr>
      <td className="py-1.5 text-zinc-500">{label}</td>
      {Object.keys(stats).map((k) => (
        <td key={k} className={`py-1.5 ${highlight?.(stats[k]) ? 'font-semibold text-emerald-600 dark:text-emerald-400' : ''}`}>
          {get(stats[k])}
        </td>
      ))}
    </tr>
  )
}
