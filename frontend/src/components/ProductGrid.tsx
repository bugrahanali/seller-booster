import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { compact, FLAG_LABEL, money, num, pct, platform, relative, sellerLabel, usd } from '../format'
import { useSession } from '../session'
import type { Content, DeepenOptions, Estimate, ProductChange, TopicProduct as Product } from '../types'

type Sort = 'default' | 'price_asc' | 'price_desc' | 'rating' | 'reviews'

interface Props {
  topicId: number
  products: Product[]
  content: Content[]
  changes?: Record<string, ProductChange>
  supportsReviews: boolean
  deepening: boolean
  onOpen: (p: Product) => void
  onDeepen: (ids: number[], opts: DeepenOptions) => void
  onExclude: (ids: number[]) => void
}

export function ProductGrid({ topicId, products, content, changes, supportsReviews, deepening, onOpen, onDeepen, onExclude }: Props) {
  // Seçim sadece "derinleştir" ve "konudan çıkar" için var; ikisi de demo hesabında kapalı.
  const { readOnly } = useSession()
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [sort, setSort] = useState<Sort>('default')
  const [filter, setFilter] = useState('')

  const counts = useMemo(() => {
    const m = new Map<number, { review: number; qna: number }>()
    for (const c of content) {
      const e = m.get(c.product_id) ?? { review: 0, qna: 0 }
      e[c.kind] += 1
      m.set(c.product_id, e)
    }
    return m
  }, [content])

  const shown = useMemo(() => {
    const q = filter.trim().toLocaleLowerCase('tr')
    const list = products.filter(
      (p) => !q || `${p.name ?? ''} ${p.brand ?? ''}`.toLocaleLowerCase('tr').includes(q),
    )
    const by = (f: (p: Product) => number | null, dir = 1) =>
      [...list].sort((a, b) => {
        const x = f(a)
        const y = f(b)
        if (x == null) return y == null ? 0 : 1
        if (y == null) return -1
        return (x - y) * dir
      })
    const sorted =
      sort === 'price_asc' ? by((p) => p.price)
      : sort === 'price_desc' ? by((p) => p.price, -1)
      : sort === 'rating' ? by((p) => p.rating, -1)
      : sort === 'reviews' ? by((p) => p.review_count, -1)
      : list
    return [...sorted.filter((p) => p.is_mine), ...sorted.filter((p) => !p.is_mine)]
  }, [products, sort, filter])

  const toggle = (id: number) =>
    setSelected((s) => {
      const n = new Set(s)
      if (n.has(id)) n.delete(id)
      else n.add(id)
      return n
    })

  return (
    <section>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold">
          Ürünler <span className="font-normal text-zinc-500">({products.length})</span>
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          <input className="input w-48 py-1.5" placeholder="Ürün ya da marka ara" value={filter} onChange={(e) => setFilter(e.target.value)} />
          <select className="input w-auto py-1.5" value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label="Sırala">
            <option value="default">Pazar sırası</option>
            <option value="price_asc">Fiyat: artan</option>
            <option value="price_desc">Fiyat: azalan</option>
            <option value="rating">Puan</option>
            <option value="reviews">Yorum sayısı</option>
          </select>
          {!readOnly && (
            <button type="button" className="btn py-1.5 text-xs" onClick={() =>
              setSelected(selected.size === shown.length ? new Set() : new Set(shown.map((p) => p.product_id)))}>
              {selected.size === shown.length && shown.length ? 'Seçimi kaldır' : 'Tümünü seç'}
            </button>
          )}
        </div>
      </div>

      {selected.size > 0 && (
        <DeepenBar
          topicId={topicId}
          ids={[...selected]}
          supportsReviews={supportsReviews}
          busy={deepening}
          onClear={() => setSelected(new Set())}
          onDeepen={(opts) => onDeepen([...selected], opts)}
          onExclude={() => { onExclude([...selected]); setSelected(new Set()) }}
        />
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
        {shown.map((p) => (
          <ProductCard key={p.product_id} p={p} selected={selected.has(p.product_id)} counts={counts.get(p.product_id)}
            change={changes?.[String(p.product_id)]} onToggle={readOnly ? undefined : () => toggle(p.product_id)} onOpen={() => onOpen(p)} />
        ))}
      </div>
    </section>
  )
}

function ProductCard(props: {
  p: Product
  selected: boolean
  counts?: { review: number; qna: number }
  change?: ProductChange
  /** Verilmezse kartta seçim kutusu çıkmaz (demo). */
  onToggle?: () => void
  onOpen: () => void
}) {
  const { p, selected, counts, change, onToggle, onOpen } = props
  const flags = Object.entries(p.flags ?? {}).filter(([, v]) => v).map(([k]) => FLAG_LABEL[k])
  const out = p.stock_status === 'OUT_OF_STOCK'
  const seller = sellerLabel(p.seller_name, p.seller_id)
  const meta = [
    p.orders_label && `${p.orders_label} sipariş`,
    p.favorites != null && `${compact(p.favorites)} favori`,
    p.variant_count && p.variant_count > 1 && `${p.variant_count} varyant`,
  ].filter(Boolean) as string[]
  const priceChange = change?.price
  return (
    <article
      className={`card group relative flex flex-col overflow-hidden transition hover:shadow-md ${
        selected ? 'ring-2 ring-indigo-500' : ''
      } ${p.is_mine ? 'border-indigo-400 dark:border-indigo-500/60' : ''}`}
    >
      {onToggle && (
        <label className="absolute left-2 top-2 z-10 grid h-6 w-6 cursor-pointer place-items-center rounded-md bg-white/90 shadow-sm dark:bg-zinc-900/90">
          <input type="checkbox" checked={selected} onChange={onToggle} className="accent-indigo-600" aria-label="Ürünü seç" />
        </label>
      )}
      {p.is_mine && (
        <span className="chip absolute right-2 top-2 z-10 bg-indigo-600 text-white">Senin ürünün</span>
      )}
      <button type="button" onClick={onOpen} className="flex flex-1 flex-col text-left">
        <div className="relative aspect-square w-full bg-zinc-100 dark:bg-zinc-800">
          {p.image_url ? (
            <img src={p.image_url} alt="" loading="lazy" referrerPolicy="no-referrer"
              className={`h-full w-full object-contain p-2 ${out ? 'opacity-50 grayscale' : ''}`} />
          ) : (
            <div className="grid h-full place-items-center text-xs text-zinc-400">Görsel yok</div>
          )}
          {out && <span className="chip absolute bottom-2 left-2 bg-zinc-800 text-white">Stokta yok</span>}
          <span className="chip absolute bottom-2 right-2 bg-white/90 text-zinc-700 shadow-sm dark:bg-zinc-900/90 dark:text-zinc-200">
            {platform(p.marketplace)}
          </span>
        </div>
        <div className="flex flex-1 flex-col gap-1 p-3">
          <p className="truncate text-[11px] text-zinc-500" title={seller ? `${p.brand ?? ''} · ${seller}` : undefined}>
            <span className="font-medium uppercase tracking-wide">{p.brand ?? '—'}</span>
            {seller && <> · {seller}{p.seller_score != null && ` (${num(p.seller_score, 1)})`}</>}
          </p>
          <h3 className="line-clamp-2 text-sm leading-snug">{p.name}</h3>
          <div className="mt-auto flex items-end justify-between gap-2 pt-1">
            <span className="flex flex-col">
              {priceChange && (
                <span className="text-[11px] text-zinc-400">
                  <s>{money(priceChange.old, p.currency)}</s>{' '}
                  <span className={priceChange.new < priceChange.old ? 'text-emerald-600' : 'text-rose-600'}>{pct(priceChange.pct, true)}</span>
                </span>
              )}
              <span className="text-base font-semibold">{money(p.price, p.currency)}</span>
            </span>
            <span className="text-xs text-zinc-500">
              {p.rating != null ? <>★ {num(p.rating, 1)}</> : '—'}
              {p.review_count != null && <span className="text-zinc-400"> ({compact(p.review_count)})</span>}
            </span>
          </div>
          {meta.length > 0 && <p className="truncate text-[11px] text-zinc-500">{meta.join(' · ')}</p>}
          {(p.times_seen > 1 || !p.in_latest) && (
            <div className="flex items-center justify-between gap-2 text-[11px] text-zinc-500">
              <span>{p.in_latest ? `${p.times_seen} taramada görüldü` : `Son taramada yok · ${relative(p.last_seen)}`}</span>
              {p.price_series.length > 1 && <Sparkline values={p.price_series} />}
            </div>
          )}
          {(flags.length > 0 || counts || change?.new || change?.seller) && (
            <div className="flex flex-wrap gap-1 pt-1">
              {change?.new && <span className="chip bg-indigo-600 text-white">Yeni</span>}
              {change?.seller && <span className="chip bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300">Satıcı değişti</span>}
              {flags.map((f) => (
                <span key={f} className="chip bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">{f}</span>
              ))}
              {counts?.review ? <span className="chip bg-indigo-50 text-indigo-700 dark:bg-indigo-500/10 dark:text-indigo-300">{counts.review} yorum</span> : null}
              {counts?.qna ? <span className="chip bg-indigo-50 text-indigo-700 dark:bg-indigo-500/10 dark:text-indigo-300">{counts.qna} S-C</span> : null}
            </div>
          )}
        </div>
      </button>
    </article>
  )
}

function Sparkline({ values }: { values: number[] }) {
  const min = Math.min(...values)
  const max = Math.max(...values)
  const span = max - min || 1
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * 56},${14 - ((v - min) / span) * 12}`).join(' ')
  const last = values[values.length - 1]
  const first = values[0]
  const color = last < first ? '#10b981' : last > first ? '#f43f5e' : '#a1a1aa'
  return (
    <svg width="58" height="16" viewBox="-1 0 58 16" role="img" aria-label="Fiyat trendi">
      <polyline points={pts} fill="none" stroke={color} strokeWidth="1.5" />
    </svg>
  )
}

function DeepenBar(props: {
  topicId: number
  ids: number[]
  supportsReviews: boolean
  busy: boolean
  onClear: () => void
  onDeepen: (opts: DeepenOptions) => void
  onExclude: () => void
}) {
  const { topicId, ids, supportsReviews, busy, onClear, onDeepen, onExclude } = props
  const [opts, setOpts] = useState<DeepenOptions>({
    include_details: !supportsReviews,
    include_reviews: supportsReviews,
    max_reviews: 20,
    include_qna: false,
    max_qna: 10,
    skip_recent_reviews: true,
  })
  const [estimate, setEstimate] = useState<Estimate | null>(null)
  const nothing = !opts.include_details && !opts.include_reviews && !opts.include_qna
  const idsKey = ids.join(',')

  useEffect(() => {
    if (nothing) return
    const t = setTimeout(() => api.deepenEstimate(topicId, ids, opts).then(setEstimate).catch(() => setEstimate(null)), 300)
    return () => clearTimeout(t)
  }, [topicId, idsKey, opts, nothing]) // eslint-disable-line react-hooks/exhaustive-deps
  const shownEstimate = nothing ? null : estimate
  const blocked = nothing || !!shownEstimate?.nothing_to_do

  const set = (patch: Partial<DeepenOptions>) => setOpts((o) => ({ ...o, ...patch }))
  return (
    <div className="sticky top-2 z-20 mb-3 flex flex-wrap items-center gap-3 rounded-xl border border-indigo-300 bg-indigo-50/95 px-4 py-2.5 text-sm shadow-sm backdrop-blur dark:border-indigo-500/40 dark:bg-indigo-950/90">
      <span className="font-semibold">{ids.length} ürün seçildi</span>
      <span className="text-zinc-500">Derinleştir:</span>
      <label className="flex items-center gap-1.5">
        <input type="checkbox" className="accent-indigo-600" checked={opts.include_details} onChange={(e) => set({ include_details: e.target.checked })} />
        Detay
      </label>
      <label className={`flex items-center gap-1.5 ${supportsReviews ? '' : 'opacity-50'}`}>
        <input type="checkbox" className="accent-indigo-600" disabled={!supportsReviews} checked={opts.include_reviews}
          onChange={(e) => set({ include_reviews: e.target.checked })} />
        Yorum
        <input type="number" min={1} max={50} value={opts.max_reviews} disabled={!opts.include_reviews} aria-label="Ürün başına yorum"
          onChange={(e) => set({ max_reviews: Math.max(1, Math.min(50, Number(e.target.value) || 1)) })}
          className="w-14 rounded border border-zinc-300 bg-white px-1.5 py-0.5 text-xs dark:border-zinc-700 dark:bg-zinc-950" />
      </label>
      <label className={`flex items-center gap-1.5 ${supportsReviews ? '' : 'opacity-50'}`}>
        <input type="checkbox" className="accent-indigo-600" disabled={!supportsReviews} checked={opts.include_qna}
          onChange={(e) => set({ include_qna: e.target.checked })} />
        Soru-cevap
      </label>
      {opts.include_reviews && (
        <label className="flex items-center gap-1.5 text-xs text-zinc-600 dark:text-zinc-400" title="Bu ürünlerin yorumları son 7 günde çekildiyse tekrar para ödeme">
          <input type="checkbox" className="accent-indigo-600" checked={opts.skip_recent_reviews}
            onChange={(e) => set({ skip_recent_reviews: e.target.checked })} />
          Son 7 günde yorumu çekilenleri atla
        </label>
      )}
      <span className="ml-auto text-right text-zinc-600 dark:text-zinc-400">
        {shownEstimate && !shownEstimate.nothing_to_do && `en fazla ${usd(shownEstimate.total_usd)}`}
        {shownEstimate?.note && <span className="block text-[11px] text-amber-700 dark:text-amber-400">{shownEstimate.note}</span>}
      </span>
      <button type="button" className="btn py-1.5 text-xs text-rose-600 dark:text-rose-400" title="Seçili ürünleri bu konunun listesinden, istatistiklerinden ve AI analizinden gizle (geri alınabilir)" onClick={onExclude}>Konudan çıkar</button>
      <button type="button" className="btn py-1.5 text-xs" onClick={onClear}>Vazgeç</button>
      <button type="button" className="btn-primary py-1.5 text-xs" disabled={busy || blocked} onClick={() => onDeepen(opts)}>
        {busy ? 'Çekiliyor…' : 'Seçilileri derinleştir'}
      </button>
    </div>
  )
}
