import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { perThousand, usd } from '../format'
import type { ActorKey, Estimate, Meta, Mode, ScrapeForm as Form, TopicChoice, TopicResolution } from '../types'

const MODES: { key: Mode; label: string; hint: string }[] = [
  { key: 'keyword', label: 'Arama kelimesi', hint: 'Pazarda bir kelimeyi tara' },
  { key: 'listing_url', label: 'Kategori linki', hint: 'Bir kategori ya da arama sayfası' },
  { key: 'product_urls', label: 'Ürün linkleri', hint: 'Belirli ürünleri takip et' },
  { key: 'mine', label: 'Benim ürünüm', hint: 'Kendi ürününü rakiplerle kıyasla' },
]

const lines = (s: string) => s.split('\n').map((l) => l.trim()).filter(Boolean)

interface Props {
  meta: Meta
  busy: boolean
  onSubmit: (form: Form, autoAnalyze: boolean, topic: TopicChoice | null) => void
  presetTopic?: { id: number; name: string } | null
  onClearPreset?: () => void
}

export function ScrapeForm({ meta, busy, onSubmit, presetTopic = null, onClearPreset }: Props) {
  const [actor, setActor] = useState<ActorKey>('trendyol')
  const [mode, setMode] = useState<Mode>('keyword')
  const [keyword, setKeyword] = useState('')
  const [listingText, setListingText] = useState('')
  const [productText, setProductText] = useState('')
  const [myUrl, setMyUrl] = useState('')
  const [rivalScope, setRivalScope] = useState<'keyword' | 'listing'>('keyword')
  const [marketplaces, setMarketplaces] = useState<string[]>(['www.trendyol.com'])
  const [maxResults, setMaxResults] = useState(20)
  const [details, setDetails] = useState(false)
  const [reviews, setReviews] = useState(false)
  const [maxReviews, setMaxReviews] = useState(20)
  const [qna, setQna] = useState(false)
  const [maxQna, setMaxQna] = useState(10)
  const [autoAnalyze, setAutoAnalyze] = useState(true)
  const [estimate, setEstimate] = useState<Estimate | null>(null)
  const [error, setError] = useState<string | null>(null)

  const [showFields, setShowFields] = useState(false)
  const actorMeta = meta.actors.find((a) => a.key === actor)!
  const prices = actorMeta.prices
  const site = actorMeta.site
  const supportsReviews = actorMeta.supports_reviews

  const form: Form = useMemo(
    () => ({
      actor_key: actor,
      mode,
      max_results: maxResults,
      keyword: mode === 'keyword' || (mode === 'mine' && rivalScope === 'keyword') ? keyword : '',
      listing_urls: mode === 'listing_url' || (mode === 'mine' && rivalScope === 'listing') ? lines(listingText) : [],
      product_urls: mode === 'product_urls' ? lines(productText) : [],
      my_url: mode === 'mine' ? myUrl.trim() : '',
      marketplaces: actor === 'generic' ? marketplaces : [site ?? ''],
      include_details: details,
      include_reviews: supportsReviews && reviews,
      max_reviews: maxReviews,
      include_qna: supportsReviews && qna,
      max_qna: maxQna,
    }),
    [actor, mode, maxResults, keyword, rivalScope, listingText, productText, myUrl, marketplaces, details, reviews, maxReviews, qna, maxQna, site, supportsReviews],
  )

  const missing =
    mode === 'mine' && !form.my_url ? 'Kendi ürününün linkini gir.'
    : (mode === 'keyword' || (mode === 'mine' && rivalScope === 'keyword')) && !form.keyword.trim() ? 'Bir arama kelimesi gir.'
    : (mode === 'listing_url' || (mode === 'mine' && rivalScope === 'listing')) && !form.listing_urls.length ? 'En az bir kategori linki gir.'
    : mode === 'product_urls' && !form.product_urls.length ? 'En az bir ürün linki gir.'
    : actor === 'generic' && !marketplaces.length ? 'En az bir marketplace seç.'
    : null

  useEffect(() => {
    if (missing) return
    const t = setTimeout(() => {
      api
        .estimate(form)
        .then((e) => {
          setEstimate(e)
          setError(null)
        })
        .catch((e: Error) => {
          setEstimate(null)
          setError(e.message)
        })
    }, 350)
    return () => clearTimeout(t)
  }, [form, missing])

  const shownError = missing ?? error

  const [resolution, setResolution] = useState<TopicResolution | null>(null)
  const [topicPick, setTopicPick] = useState<number | 'new' | null>(null)
  const [newTopicName, setNewTopicName] = useState('')

  useEffect(() => {
    if (missing) return
    const t = setTimeout(() => {
      api
        .resolveTopic(form)
        .then((r) => {
          setResolution(r)
          setNewTopicName(r.suggested_name)
          setTopicPick(r.exact ? r.exact.id : r.suggestions.length ? null : 'new')
        })
        .catch(() => setResolution(null))
    }, 400)
    return () => clearTimeout(t)
  }, [form, missing])

  const topicChoice: TopicChoice | null =
    presetTopic ? { topic_id: presetTopic.id }
    : topicPick === 'new' ? { new_topic_name: newTopicName.trim() || (resolution?.suggested_name ?? '') }
    : typeof topicPick === 'number' ? { topic_id: topicPick }
    : null
  const blockReason =
    shownError ?? (resolution && !missing && !topicChoice ? 'Bu arama hangi konuya eklensin? Aşağıdan seç.' : null)

  const foreign = foreignHosts(form, meta.marketplaces)

  const showKeyword = mode === 'keyword' || (mode === 'mine' && rivalScope === 'keyword')
  const showListing = mode === 'listing_url' || (mode === 'mine' && rivalScope === 'listing')

  return (
    <form
      className="card p-5"
      onSubmit={(e) => {
        e.preventDefault()
        if (!blockReason) onSubmit(form, autoAnalyze, topicChoice)
      }}
    >
      <div className="grid gap-4 md:grid-cols-[180px_1fr]">
        <div>
          <span className="label">Pazar yeri</span>
          <div className="flex flex-col gap-1.5">
            {meta.actors.map((a) => (
              <button
                type="button"
                key={a.key}
                onClick={() => {
                  setActor(a.key)
                  if (a.site) setMarketplaces([a.site])
                  if (maxResults < a.min_results) setMaxResults(a.min_results)
                }}
                className={`flex items-center justify-between rounded-lg border px-3 py-2 text-left text-sm transition ${
                  actor === a.key
                    ? 'border-indigo-500 bg-indigo-50 text-indigo-900 dark:bg-indigo-500/10 dark:text-indigo-100'
                    : 'border-zinc-200 hover:bg-zinc-50 dark:border-zinc-800 dark:hover:bg-zinc-800/60'
                }`}
              >
                <span className="font-medium">{a.label}</span>
                <span className="text-[11px] text-zinc-500">{perThousand(a.prices.product)}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-4">
          <div>
            <span className="label">Ne taranacak?</span>
            <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4">
              {MODES.map((m) => (
                <button
                  type="button"
                  key={m.key}
                  title={m.hint}
                  onClick={() => setMode(m.key)}
                  className={`rounded-lg border px-3 py-2 text-sm transition ${
                    mode === m.key
                      ? 'border-indigo-500 bg-indigo-50 font-medium text-indigo-900 dark:bg-indigo-500/10 dark:text-indigo-100'
                      : 'border-zinc-200 hover:bg-zinc-50 dark:border-zinc-800 dark:hover:bg-zinc-800/60'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>

          {mode === 'mine' && (
            <div className="grid gap-3 sm:grid-cols-[1fr_auto]">
              <div>
                <label className="label" htmlFor="my-url">Kendi ürününün linki</label>
                <input id="my-url" className="input" value={myUrl} onChange={(e) => setMyUrl(e.target.value)}
                  placeholder="https://www.trendyol.com/marka/urun-adi-p-123456789" />
              </div>
              <div>
                <span className="label">Rakipleri nereden bulalım?</span>
                <div className="flex gap-1">
                  {(['keyword', 'listing'] as const).map((s) => (
                    <button type="button" key={s} onClick={() => setRivalScope(s)}
                      className={`rounded-lg border px-3 py-2 text-sm ${rivalScope === s ? 'border-indigo-500 bg-indigo-50 dark:bg-indigo-500/10' : 'border-zinc-200 dark:border-zinc-800'}`}>
                      {s === 'keyword' ? 'Kelime' : 'Kategori'}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {showKeyword && (
            <div>
              <label className="label" htmlFor="kw">{mode === 'mine' ? 'Rakip arama kelimesi' : 'Arama kelimesi'}</label>
              <input id="kw" className="input" value={keyword} onChange={(e) => setKeyword(e.target.value)}
                placeholder="kablosuz kulaklık" />
            </div>
          )}
          {showListing && (
            <div>
              <label className="label" htmlFor="listing">Kategori ya da arama sayfası linkleri (her satıra bir tane)</label>
              <textarea id="listing" className="input min-h-20" value={listingText} onChange={(e) => setListingText(e.target.value)}
                placeholder="https://www.trendyol.com/kablosuz-kulaklik-x-c104245" />
            </div>
          )}
          {mode === 'product_urls' && (
            <div>
              <label className="label" htmlFor="products">Ürün linkleri (her satıra bir tane)</label>
              <textarea id="products" className="input min-h-24" value={productText} onChange={(e) => setProductText(e.target.value)}
                placeholder="https://www.trendyol.com/marka/urun-p-123456789" />
            </div>
          )}

          {actor === 'generic' && (
            <div>
              <label className="label" htmlFor="mp">Marketplace(ler)</label>
              <div className="flex flex-wrap items-center gap-1.5">
                {marketplaces.map((m) => (
                  <span key={m} className="chip gap-1 bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-200">
                    {m}
                    <button type="button" aria-label={`${m} kaldır`} className="opacity-60 hover:opacity-100"
                      onClick={() => setMarketplaces(marketplaces.filter((x) => x !== m))}>×</button>
                  </span>
                ))}
                <select id="mp" className="input w-auto py-1" value=""
                  onChange={(e) => e.target.value && setMarketplaces([...new Set([...marketplaces, e.target.value])])}>
                  <option value="">+ ekle</option>
                  {meta.marketplaces.filter((m) => !marketplaces.includes(m)).map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </div>
            </div>
          )}

          <div className="grid gap-4 lg:grid-cols-[160px_1fr]">
            <div>
              <label className="label" htmlFor="max">Ürün sayısı</label>
              <input id="max" type="number" className="input" min={actorMeta.min_results} max={meta.max_results}
                value={maxResults} disabled={mode === 'product_urls'}
                onChange={(e) => setMaxResults(Number(e.target.value) || actorMeta.min_results)} />
              {actorMeta.min_results > 1 && <p className="mt-1 text-[11px] text-zinc-500">En az {actorMeta.min_results}</p>}
            </div>
            <div>
              <span className="label">Veri paketleri</span>
              <div className="flex flex-wrap gap-2">
                <Pack checked disabled label="Varsayılan çıktı" sub={`her zaman gelir · ${perThousand(prices.product)}`} />
                <Pack checked={details} onChange={setDetails} label="Detay"
                  sub={prices.details ? `ürün başına +${perThousand(prices.details)}` : 'ek alanlar'} />
                <Pack checked={reviews} onChange={setReviews} label="Yorumlar"
                  disabled={!actorMeta.supports_reviews}
                  sub={prices.review ? `yorum başına ${perThousand(prices.review)}` : 'bu aktörde yok'}
                  count={reviews ? maxReviews : undefined} onCount={setMaxReviews} />
                <Pack checked={qna} onChange={setQna} label="Soru-cevap"
                  disabled={!actorMeta.supports_reviews}
                  sub={prices.qna ? `kayıt başına ${perThousand(prices.qna)}` : 'bu aktörde yok'}
                  count={qna ? maxQna : undefined} onCount={setMaxQna} />
              </div>
              <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-zinc-500">
                <span>İpucu: önce sadece varsayılan çıktıyı çek, sonra ilgini çeken ürünleri seçip yorumlarını ayrıca çek. Daha ucuz.</span>
                <button type="button" className="text-indigo-600 hover:underline dark:text-indigo-400" onClick={() => setShowFields(!showFields)}>
                  {showFields ? 'Gizle' : 'Paketlerde ne gelir?'}
                </button>
              </div>
              {showFields && <PackageFields info={actorMeta.packages} label={actorMeta.label} />}
            </div>
          </div>
        </div>
      </div>

      {foreign.length > 0 && (
        <div className="mt-4 rounded-lg border border-amber-400 bg-amber-50/60 px-3 py-2 text-sm dark:bg-amber-500/10">
          <p>
            <span className="font-semibold">Türkiye dışı site seçili: </span>
            {foreign.map((f) => f.host).join(', ')}. Ürünler o ülkenin pazarından ve kendi para biriminde (örn. USD) gelir;
            TL istatistiklerine karıştırılmaz ama Türkiye pazarını yansıtmaz.
          </p>
          {foreign.some((f) => f.trAlternative) && actor === 'generic' && (
            <p className="mt-1">
              Türkiye sürümü:{' '}
              {foreign.filter((f) => f.trAlternative).map((f) => (
                <button key={f.host} type="button" className="mr-2 text-indigo-600 underline dark:text-indigo-400"
                  onClick={() => setMarketplaces(marketplaces.map((m) => (m === f.host ? f.trAlternative! : m)))}>
                  {f.trAlternative} kullan
                </button>
              ))}
            </p>
          )}
        </div>
      )}

      {presetTopic ? (
        <div className="mt-4 flex flex-wrap items-center gap-2 rounded-lg bg-indigo-50/60 px-3 py-2 text-sm dark:bg-indigo-500/10">
          <span>Konu: <span className="font-semibold">{presetTopic.name}</span> · sonuç bu konuya eklenecek</span>
          {resolution?.exact && resolution.exact.id !== presetTopic.id && !missing && (
            <span className="text-amber-700 dark:text-amber-400">
              (Bu arama şu an "{resolution.exact.name}" konusunda; buraya eklersen oradan taşınır.)
            </span>
          )}
          <button type="button" className="ml-auto text-xs text-indigo-600 hover:underline dark:text-indigo-400" onClick={onClearPreset}>
            Konuyu otomatik belirle
          </button>
        </div>
      ) : (
        resolution && !missing && (
          <TopicRow resolution={resolution} pick={topicPick} onPick={setTopicPick}
            newName={newTopicName} onNewName={setNewTopicName} />
        )
      )}

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-zinc-200 pt-4 dark:border-zinc-800">
        <div className="text-sm">
          {blockReason ? (
            <span className="text-zinc-500">{blockReason}</span>
          ) : estimate ? (
            <span className="text-zinc-600 dark:text-zinc-400" title={estimate.lines.map((l) => `${l.label}: ${l.qty} × ${usd(l.unit)} = ${usd(l.subtotal)}`).join('\n')}>
              Tahmini maliyet en fazla <span className="font-semibold text-zinc-900 dark:text-zinc-100">{usd(estimate.total_usd)}</span>
              <span className="text-zinc-400"> · {estimate.lines.map((l) => l.label).join(' + ')}</span>
              {estimate.note && <span className="block text-[11px] text-amber-600">{estimate.note}</span>}
            </span>
          ) : (
            <span className="text-zinc-400">Maliyet hesaplanıyor…</span>
          )}
        </div>
        <div className="flex items-center gap-4">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={autoAnalyze} onChange={(e) => setAutoAnalyze(e.target.checked)} className="accent-indigo-600" />
            Çekimden sonra AI analizi yap
          </label>
          <button type="submit" className="btn-primary" disabled={busy || !!blockReason}>
            {busy ? 'Çalışıyor…' : 'Verileri çek'}
          </button>
        </div>
      </div>
    </form>
  )
}

const TR_SITES = new Set(['www.trendyol.com', 'www.hepsiburada.com', 'www.n11.com'])

function isTurkish(host: string): boolean {
  return TR_SITES.has(host) || host.endsWith('.tr')
}

function foreignHosts(form: Form, known: string[]): { host: string; trAlternative: string | null }[] {
  const hosts = new Set<string>()
  if (form.actor_key === 'generic') form.marketplaces.forEach((m) => hosts.add(m))
  for (const u of [...form.product_urls, ...form.listing_urls, form.my_url]) {
    try {
      if (u) hosts.add(new URL(u).host)
    } catch {
      /* henüz geçerli bir link değil */
    }
  }
  return [...hosts]
    .filter((h) => h && !isTurkish(h))
    .map((h) => ({ host: h, trAlternative: known.includes(`${h}.tr`) ? `${h}.tr` : null }))
}

function TopicRow(props: {
  resolution: TopicResolution
  pick: number | 'new' | null
  onPick: (p: number | 'new') => void
  newName: string
  onNewName: (s: string) => void
}) {
  const { resolution, pick, onPick, newName, onNewName } = props
  if (resolution.exact) {
    return (
      <div className="mt-4 rounded-lg bg-zinc-50 px-3 py-2 text-sm dark:bg-zinc-800/50">
        Konu: <span className="font-semibold">{resolution.exact.name}</span>
        <span className="text-zinc-500"> · sonuçlar bu konudaki önceki taramalarla birlikte gösterilecek</span>
      </div>
    )
  }
  return (
    <div className={`mt-4 rounded-lg border px-3 py-2.5 text-sm ${pick === null ? 'border-amber-400 bg-amber-50/60 dark:bg-amber-500/10' : 'border-zinc-200 dark:border-zinc-800'}`}>
      {resolution.suggestions.length > 0 && (
        <p className="mb-1.5 font-medium">Bu arama mevcut bir konuya benziyor. Nereye eklensin?</p>
      )}
      <div className="flex flex-col gap-1.5">
        {resolution.suggestions.map((s) => (
          <label key={s.id} className="flex cursor-pointer items-center gap-2">
            <input type="radio" name="topic" className="accent-indigo-600" checked={pick === s.id} onChange={() => onPick(s.id)} />
            <span><span className="font-semibold">{s.name}</span> konusuna ekle <span className="text-zinc-500">(benzer arama: {s.matched})</span></span>
          </label>
        ))}
        <label className="flex cursor-pointer items-center gap-2">
          <input type="radio" name="topic" className="accent-indigo-600" checked={pick === 'new'} onChange={() => onPick('new')} />
          <span>Yeni konu:</span>
          <input className="input w-60 py-1" value={newName} onFocus={() => onPick('new')}
            onChange={(e) => onNewName(e.target.value)} aria-label="Yeni konu adı" />
        </label>
      </div>
    </div>
  )
}

function PackageFields({ info, label }: { info: Meta['actors'][number]['packages']; label: string }) {
  const cols: { title: string; items: string[] }[] = [
    { title: 'Varsayılan çıktı', items: info.base },
    { title: 'Detay', items: info.details },
    { title: 'Yorumlar', items: info.reviews },
    { title: 'Soru-cevap', items: info.qna },
  ]
  return (
    <div className="mt-2 rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {cols.map((c) => (
          <div key={c.title}>
            <p className="mb-1 text-xs font-semibold">{c.title}</p>
            {c.items.length ? (
              <ul className="space-y-0.5 text-[11px] text-zinc-600 dark:text-zinc-400">
                {c.items.map((i) => <li key={i}>• {i}</li>)}
              </ul>
            ) : (
              <p className="text-[11px] text-zinc-400">Bu aktörde yok</p>
            )}
          </div>
        ))}
      </div>
      {!info.verified && (
        <p className="mt-2 text-[11px] text-amber-700 dark:text-amber-400">
          {label} için bu liste aktörün belgelerinden alındı, henüz gerçek veriyle doğrulanmadı. İlk taramadan sonra kesinleşecek.
        </p>
      )}
    </div>
  )
}

function Pack(props: {
  label: string
  sub: string
  checked: boolean
  disabled?: boolean
  onChange?: (v: boolean) => void
  count?: number
  onCount?: (n: number) => void
}) {
  const { label, sub, checked, disabled, onChange, count, onCount } = props
  return (
    <div
      className={`flex min-w-36 items-start gap-2 rounded-lg border px-3 py-2 text-sm transition ${
        checked && !disabled ? 'border-indigo-500 bg-indigo-50/60 dark:bg-indigo-500/10' : 'border-zinc-200 dark:border-zinc-800'
      } ${disabled && !checked ? 'opacity-50' : ''}`}
    >
      <label className={`flex flex-1 items-start gap-2 ${disabled ? '' : 'cursor-pointer'}`}>
        <input type="checkbox" className="mt-0.5 accent-indigo-600" checked={checked} disabled={disabled}
          onChange={(e) => onChange?.(e.target.checked)} />
        <span>
          <span className="block font-medium">{label}</span>
          <span className="block text-[11px] text-zinc-500">{sub}</span>
        </span>
      </label>
      {count !== undefined && onCount && (
        <input type="number" min={1} max={50} value={count} aria-label={`${label} sayısı`}
          onChange={(e) => onCount(Math.max(1, Math.min(50, Number(e.target.value) || 1)))}
          className="w-14 rounded border border-zinc-300 bg-white px-1.5 py-0.5 text-xs dark:border-zinc-700 dark:bg-zinc-950" />
      )}
    </div>
  )
}
