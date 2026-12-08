import { useEffect, useState } from 'react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, type HistoryPoint as Point } from '../api'
import { compact, dateTime, FLAG_LABEL, money, num, platform, sellerLabel } from '../format'
import type { Content, Product } from '../types'

const DETAIL_LABEL: Record<string, string> = {
  category: 'Kategori',
  seller: 'Satıcı',
  seller_score: 'Satıcı puanı',
  favorites: 'Favori',
  orders_label: 'Sipariş',
  discount_rate: 'İndirim oranı',
  description: 'Açıklama',
  sku: 'SKU',
  gtin: 'GTIN',
  product_type: 'Ürün tipi',
  color: 'Renk',
  multi_seller: 'Birden çok satıcı',
  jet_delivery: 'Jet teslimat',
}

export function ProductModal({ product, content, onClose }: { product: Product; content: Content[]; onClose: () => void }) {
  const [history, setHistory] = useState<Point[] | null>(null)
  const reviews = content.filter((c) => c.product_id === product.product_id && c.kind === 'review')
  const qna = content.filter((c) => c.product_id === product.product_id && c.kind === 'qna')
  const facts: [string, string][] = (
    [
      ['Platform', platform(product.marketplace)],
      ['Kategori', product.category],
      ['Satıcı', sellerLabel(product.seller_name, product.seller_id)],
      ['Satıcı puanı', product.seller_score != null ? num(product.seller_score, 1) : null],
      ['Sipariş', product.orders_label],
      ['Favori', product.favorites != null ? num(product.favorites) : null],
      ['Varyant', product.variant_count != null ? String(product.variant_count) : null],
      ['Kargoya veriliş', product.delivery_days == null ? null : product.delivery_days === 0 ? 'Aynı gün' : `${product.delivery_days} gün içinde`],
    ] as [string, string | null][]
  ).filter((f): f is [string, string] => !!f[1])
  const details = Object.entries(product.details ?? {}).filter(([k, v]) => v != null && k !== 'attributes')
  const attributes = (product.details?.attributes as string[] | undefined) ?? []
  const flags = Object.entries(product.flags ?? {}).filter(([, v]) => v).map(([k]) => FLAG_LABEL[k])

  useEffect(() => {
    api.history(product.product_id).then(setHistory).catch(() => setHistory([]))
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [product.product_id, onClose])

  const points = (history ?? []).filter((h) => h.price != null).map((h) => ({ t: dateTime(h.scraped_at), price: h.price }))

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/50 p-4 md:p-10" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={product.name ?? 'Ürün'}
        className="card w-full max-w-3xl p-0" onClick={(e) => e.stopPropagation()}>
        <div className="flex gap-4 border-b border-zinc-100 p-5 dark:border-zinc-800">
          <div className="h-28 w-28 shrink-0 overflow-hidden rounded-lg bg-zinc-100 dark:bg-zinc-800">
            {product.image_url && <img src={product.image_url} alt="" referrerPolicy="no-referrer" className="h-full w-full object-contain p-1" />}
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-xs font-medium uppercase tracking-wide text-zinc-500">{product.brand}</p>
            <h2 className="font-semibold leading-snug">{product.name}</h2>
            <p className="mt-1 text-xl font-semibold">{money(product.price, product.currency)}</p>
            <p className="text-sm text-zinc-500">
              ★ {num(product.rating, 2)} · {compact(product.review_count)} değerlendirme
              {product.stock_status === 'OUT_OF_STOCK' && ' · Stokta yok'}
            </p>
            <div className="mt-1.5 flex flex-wrap gap-1">
              {flags.map((f) => <span key={f} className="chip bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">{f}</span>)}
              {product.badges
                .filter((b) => !flags.some((f) => f.toLocaleLowerCase('tr') === b.toLocaleLowerCase('tr')) && !/^(FREE_CARGO|BEST_SELLER)$/.test(b))
                .slice(0, 6)
                .map((b) => <span key={b} className="chip bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">{b}</span>)}
            </div>
          </div>
          <div className="flex flex-col items-end gap-2">
            <button type="button" className="btn px-2 py-1 text-xs" onClick={onClose} aria-label="Kapat">✕</button>
            <a href={product.url} target="_blank" rel="noreferrer" className="text-xs text-indigo-600 hover:underline dark:text-indigo-400">Ürüne git ↗</a>
          </div>
        </div>

        <div className="space-y-5 p-5">
          <div>
            <h3 className="mb-2 text-sm font-semibold">Fiyat geçmişi</h3>
            {history === null ? (
              <div className="skeleton h-40" />
            ) : points.length < 2 ? (
              <p className="text-sm text-zinc-500">
                Bu ürün henüz {points.length} kez tarandı. Aynı aramayı ileride tekrar çektikçe fiyat değişimi burada çizilecek.
              </p>
            ) : (
              <div className="h-44">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={points} margin={{ top: 4, right: 8, bottom: 0, left: -10 }}>
                    <CartesianGrid stroke="#a1a1aa33" />
                    <XAxis dataKey="t" tick={{ fontSize: 11, fill: '#a1a1aa' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#a1a1aa' }} tickFormatter={(v) => compact(v)} domain={['auto', 'auto']} />
                    <Tooltip formatter={(v) => [money(Number(v), product.currency), 'Fiyat']} />
                    <Line type="stepAfter" dataKey="price" stroke="#6366f1" strokeWidth={2} dot />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
            {history && history.length > 1 && (
              <table className="mt-3 w-full text-left text-xs">
                <thead className="text-zinc-500">
                  <tr><th className="py-1 font-medium">Tarih</th><th className="font-medium">Arama</th><th className="font-medium">Satıcı</th><th className="font-medium">Fiyat</th><th className="font-medium">Puan</th><th className="font-medium">Yorum</th><th className="font-medium">Stok</th></tr>
                </thead>
                <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
                  {[...history].reverse().map((h, i, arr) => {
                    const prev = arr[i + 1]
                    const same = prev && prev.price === h.price && (prev.seller_id ?? prev.seller_name) === (h.seller_id ?? h.seller_name) && prev.stock_status === h.stock_status
                    return (
                      <tr key={h.scraped_at} className={same ? 'text-zinc-400' : ''}>
                        <td className="py-1">{dateTime(h.scraped_at)}</td><td className="max-w-28 truncate" title={h.topic ?? ''}>{h.source}</td>
                        <td>{sellerLabel(h.seller_name, h.seller_id) ?? '—'}</td>
                        <td>{money(h.price, product.currency)}</td>
                        <td>{num(h.rating, 2)}</td>
                        <td>{compact(h.review_count)}</td>
                        <td>{h.stock_status === 'OUT_OF_STOCK' ? 'yok' : h.stock_status ? 'var' : '—'}{same && ' · değişmedi'}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            )}
          </div>

          {(facts.length > 0 || details.length > 0 || attributes.length > 0) && (
            <div>
              <h3 className="mb-2 text-sm font-semibold">Detaylar</h3>
              <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[140px_1fr]">
                {facts.map(([k, v]) => (
                  <div key={k} className="contents">
                    <dt className="text-zinc-500">{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
                {details.map(([k, v]) => (
                  <div key={k} className="contents">
                    <dt className="text-zinc-500">{DETAIL_LABEL[k] ?? k}</dt>
                    <dd className={k === 'description' ? 'line-clamp-4' : ''}>{String(v)}</dd>
                  </div>
                ))}
              </dl>
              {attributes.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1">
                  {attributes.map((a) => <span key={a} className="chip bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">{a}</span>)}
                </div>
              )}
            </div>
          )}

          {reviews.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold">Çekilen yorumlar ({reviews.length})</h3>
              <ul className="max-h-72 space-y-2 overflow-y-auto pr-1">
                {reviews.map((r, i) => (
                  <li key={i} className="rounded-lg border border-zinc-200 px-3 py-2 text-sm dark:border-zinc-800">
                    <span className={`mr-2 font-semibold ${r.rating != null && r.rating <= 2 ? 'text-rose-600' : 'text-amber-500'}`}>
                      {r.rating != null ? '★'.repeat(Math.round(r.rating)) : '—'}
                    </span>
                    {r.text}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {qna.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold">Soru-cevap ({qna.length})</h3>
              <ul className="max-h-60 space-y-2 overflow-y-auto pr-1">
                {qna.map((q, i) => (
                  <li key={i} className="rounded-lg border border-zinc-200 px-3 py-2 text-sm dark:border-zinc-800">
                    <p className="font-medium">S: {q.text}</p>
                    {q.answer && <p className="text-zinc-600 dark:text-zinc-400">C: {q.answer}</p>}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
