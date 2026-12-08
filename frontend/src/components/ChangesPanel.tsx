import { useState } from 'react'
import { dateTime, money, pct, platformKeyLabel } from '../format'
import type { ChangeItem, Changes } from '../types'

const STOCK: Record<string, string> = { IN_STOCK: 'stokta', OUT_OF_STOCK: 'stok bitti' }

export function ChangesPanel({ changes, currency, onOpen }: {
  changes: Changes
  currency: string | null
  onOpen: (productId: number) => void
}) {
  const [all, setAll] = useState(false)
  const c = changes.counts
  const nothing = !changes.items.length
  const shown = all ? changes.items : changes.items.slice(0, 8)

  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold">Önceki taramaya göre ne değişti</h2>
        <p className="text-[11px] text-zinc-500">
          {changes.scopes.map((s) => `${s.label} · ${platformKeyLabel(s.actor)}: ${dateTime(s.previous_at)} → ${dateTime(s.latest_at)}`).join('  |  ')}
        </p>
      </div>

      {nothing ? (
        <p className="mt-3 rounded-lg bg-zinc-50 px-3 py-2 text-sm text-zinc-600 dark:bg-zinc-800/50 dark:text-zinc-400">
          Değişiklik yok. {c.unchanged} ürünün fiyatı, satıcısı ve stok durumu bir önceki taramayla aynı.
        </p>
      ) : (
        <>
          <div className="mt-3 grid grid-cols-3 gap-2 md:grid-cols-6">
            <Count label="Fiyatı değişen" value={c.price} />
            <Count label="Satıcısı değişen" value={c.seller} />
            <Count label="Stoğu değişen" value={c.stock} />
            <Count label="Yeni giren" value={c.new} />
            <Count label="Listeden düşen" value={c.dropped} />
            <Count label="Değişmeyen" value={c.unchanged} muted />
          </div>
          <ul className="mt-3 divide-y divide-zinc-100 text-sm dark:divide-zinc-800">
            {shown.map((item) => (
              <li key={`${item.type}-${item.product_id}`} className="flex items-center justify-between gap-3 py-1.5">
                {item.type === 'dropped' ? (
                  <span className="truncate text-zinc-500">{item.name}</span>
                ) : (
                  <button type="button" className="truncate text-left hover:underline" onClick={() => onOpen(item.product_id)}>
                    {item.name}
                  </button>
                )}
                <span className="flex shrink-0 flex-wrap justify-end gap-x-3 text-right">
                  {describe(item, currency)}
                </span>
              </li>
            ))}
          </ul>
          {changes.items.length > 8 && (
            <button type="button" className="mt-2 text-xs text-indigo-600 hover:underline dark:text-indigo-400" onClick={() => setAll(!all)}>
              {all ? 'Daha az göster' : `Tümünü göster (${changes.items.length})`}
            </button>
          )}
        </>
      )}
    </section>
  )
}

function describe(item: ChangeItem, currency: string | null) {
  if (item.type === 'new') {
    return <span className="text-indigo-600 dark:text-indigo-400">yeni girdi · {money(item.price as number, currency)}</span>
  }
  if (item.type === 'dropped') {
    return <span className="text-zinc-500">listeden düştü</span>
  }
  const parts = []
  if (item.price && typeof item.price === 'object') {
    const down = item.price.new < item.price.old
    parts.push(
      <span key="p" className={down ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}>
        {money(item.price.old, currency)} → {money(item.price.new, currency)} ({pct(item.price.pct, true)})
      </span>,
    )
  }
  if (item.seller) {
    parts.push(<span key="s" className="text-amber-700 dark:text-amber-400">satıcı: {item.seller.old} → {item.seller.new}</span>)
  }
  if (item.stock) {
    parts.push(
      <span key="st" className={item.stock.new === 'OUT_OF_STOCK' ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-600 dark:text-emerald-400'}>
        {STOCK[item.stock.new] ?? item.stock.new}
      </span>,
    )
  }
  return parts
}

function Count({ label, value, muted }: { label: string; value: number; muted?: boolean }) {
  return (
    <div className="rounded-lg bg-zinc-50 px-3 py-2 dark:bg-zinc-800/50">
      <p className="text-[11px] text-zinc-500">{label}</p>
      <p className={`text-lg font-semibold ${muted || !value ? 'text-zinc-400' : ''}`}>{value}</p>
    </div>
  )
}
