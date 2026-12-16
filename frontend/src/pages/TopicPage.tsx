import { useCallback, useEffect, useMemo, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { api, waitForJob } from '../api'
import { AnalysisPanel } from '../components/AnalysisPanel'
import { ChangesPanel } from '../components/ChangesPanel'
import { Charts } from '../components/Charts'
import { Metrics, PositionCard } from '../components/Metrics'
import { PlatformCompare } from '../components/PlatformCompare'
import { ProductGrid } from '../components/ProductGrid'
import { ProductModal } from '../components/ProductModal'
import { JobBar, type Notice, NoticeBar } from '../components/Status'
import { dateTime, money, platform, platformKeyLabel, relative, usd } from '../format'
import { useSession } from '../session'
import type { AnalysisKind, DeepenOptions, DeletePreview, Estimate, Job, Meta, TopicDetail, TopicProduct, TopicSummary } from '../types'

const REVIEW_SITES = new Set(['www.trendyol.com', 'www.hepsiburada.com'])

interface Props {
  topicId: number
  meta: Meta
  topics: TopicSummary[]
  onTopicsChanged: () => void
}

export function TopicPage({ topicId, meta, topics, onTopicsChanged }: Props) {
  const { readOnly } = useSession()
  const navigate = useNavigate()
  const location = useLocation()
  const [platform, setPlatform] = useState<string | null>(null)
  const [data, setData] = useState<TopicDetail | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [onlyLatest, setOnlyLatest] = useState(true)
  const [job, setJob] = useState<Job | null>(null)
  const [notice, setNotice] = useState<Notice | null>(() => {
    const n = (location.state as { notice?: string } | null)?.notice
    return n ? { tone: 'info', text: n } : null
  })
  const [loading, setLoading] = useState<Partial<Record<AnalysisKind, boolean>>>({})
  const [errors, setErrors] = useState<Partial<Record<AnalysisKind, string>>>({})
  const [open, setOpen] = useState<TopicProduct | null>(null)
  const [refreshPlan, setRefreshPlan] = useState<(Estimate & { force: boolean }) | null>(null)

  const load = useCallback(
    () => api.topic(topicId, platform).then((d) => { setData(d); setLoadError(null) }).catch((e: Error) => setLoadError(e.message)),
    [topicId, platform],
  )
  useEffect(() => {
    load()
  }, [load])

  const closeModal = useCallback(() => setOpen(null), [])
  const shown = useMemo(
    () => (data ? (onlyLatest ? data.products.filter((p) => p.in_latest) : data.products) : []),
    [data, onlyLatest],
  )

  async function runJob(start: () => Promise<{ job: Job }>, after: (final: Job) => void) {
    setNotice(null)
    try {
      const { job: started } = await start()
      setJob(started)
      const final = await waitForJob(started.id, setJob)
      await load()
      onTopicsChanged()
      after(final)
    } catch (e) {
      setNotice({ tone: 'error', text: (e as Error).message })
    } finally {
      setJob(null)
    }
  }

  async function exclude(ids: number[]) {
    try {
      await api.exclude(topicId, ids)
      setNotice({
        tone: 'success',
        text: `${ids.length} ürün konudan çıkarıldı. İstatistikler güncellendi; AI analizini yeniden üretmek isteyebilirsin.`,
        actions: [{ label: 'Geri al', onClick: () => restore(ids) }],
      })
      await load()
      onTopicsChanged()
    } catch (e) {
      setNotice({ tone: 'error', text: (e as Error).message })
    }
  }

  async function restore(ids: number[]) {
    try {
      await api.include(topicId, ids)
      setNotice({ tone: 'success', text: `${ids.length} ürün konuya geri alındı.` })
      await load()
      onTopicsChanged()
    } catch (e) {
      setNotice({ tone: 'error', text: (e as Error).message })
    }
  }

  async function generate(kind: AnalysisKind) {
    setLoading((l) => ({ ...l, [kind]: true }))
    setErrors((e) => ({ ...e, [kind]: undefined }))
    try {
      await api.analyze(topicId, kind)
      await load()
    } catch (e) {
      setErrors((er) => ({ ...er, [kind]: (e as Error).message }))
    } finally {
      setLoading((l) => ({ ...l, [kind]: false }))
    }
  }

  function deepen(ids: number[], opts: DeepenOptions) {
    runJob(() => api.deepen(topicId, ids, opts), (final) =>
      setNotice({ tone: final.status === 'done' ? 'success' : 'error', text: final.status === 'done' ? final.message : final.error ?? final.message }))
  }

  async function planRefresh(force = false) {
    try {
      setRefreshPlan({ ...(await api.refreshEstimate(topicId, force)), force })
    } catch (e) {
      setNotice({ tone: 'error', text: (e as Error).message })
    }
  }

  function refresh(force: boolean) {
    setRefreshPlan(null)
    runJob(() => api.refresh(topicId, force), (final) => {
      const extra = [final.timeout_note, final.analysis_error].filter(Boolean).join(' ')
      setNotice({
        tone: final.status === 'done' ? 'success' : 'error',
        text: final.status === 'done' ? `Konu yenilendi: ${final.result_count} ürün çekildi. ${extra}` : final.error ?? final.message,
      })
    })
  }

  if (loadError) return <div className="card p-5 text-sm text-rose-600">{loadError}</div>
  if (!data) return <div className="skeleton h-40" />

  const supportsReviews = data.products.some((p) => REVIEW_SITES.has(p.marketplace ?? ''))
  const total = data.platforms.reduce((s, p) => s + p.count, 0)
  const lastRun = data.runs[0]

  return (
    <div className="space-y-5">
      <header className="card p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold">{data.name}</h1>
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs">
              {data.keys.map((k) => (
                <span key={k.id} className="chip bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">{k.display}</span>
              ))}
              <span className="text-zinc-500">
                · {data.runs.length} tarama{lastRun ? ` · son: ${dateTime(lastRun.created_at)}` : ''}
              </span>
            </div>
          </div>
          {!readOnly && (
            <div className="flex gap-2">
              <button type="button" className="btn text-zinc-600 dark:text-zinc-300"
                title="Kelimeyi ya da linki değiştirerek bu konuya yeni bir tarama ekle"
                onClick={() => navigate('/yeni', { state: { topic: { id: data.id, name: data.name } } })}>
                Bu konuda farklı arama yap
              </button>
              <button type="button" className="btn-primary" disabled={!!job}
                title="Bu konudaki aramaları aynı ayarlarla yeniden tara"
                onClick={() => planRefresh(false)}>
                Aynı aramaları tekrar tara
              </button>
            </div>
          )}
        </div>

        {refreshPlan && (
          <div className="mt-3 flex flex-wrap items-center gap-3 rounded-lg border border-indigo-300 bg-indigo-50/60 px-3 py-2 text-sm dark:border-indigo-500/40 dark:bg-indigo-500/10">
            {refreshPlan.nothing_to_do ? (
              <span className="flex-1">{refreshPlan.note ?? 'Yenilenecek arama yok.'}</span>
            ) : (
              <span className="flex-1">
                Tekrar taranacak: <b>{refreshPlan.searches?.join(', ')}</b> · en fazla <b>{usd(refreshPlan.total_usd)}</b>
                {refreshPlan.note && <span className="block text-[11px] text-amber-700 dark:text-amber-400">{refreshPlan.note}</span>}
              </span>
            )}
            {refreshPlan.nothing_to_do && refreshPlan.note?.includes('saatte') && (
              <button type="button" className="btn py-1.5 text-xs" onClick={() => planRefresh(true)}>Yine de yenile</button>
            )}
            {!refreshPlan.nothing_to_do && (
              <button type="button" className="btn-primary py-1.5 text-xs" onClick={() => refresh(refreshPlan.force)}>
                Onayla ve çek
              </button>
            )}
            <button type="button" className="btn py-1.5 text-xs" onClick={() => setRefreshPlan(null)}>Vazgeç</button>
          </div>
        )}

        {data.platforms.length > 1 && (
          <div className="mt-4 flex flex-wrap gap-1.5">
            <Tab active={!platform} onClick={() => setPlatform(null)} label="Tümü" count={total} />
            {data.platforms.map((p) => (
              <Tab key={p.key} active={platform === p.key} onClick={() => setPlatform(p.key)} label={platformKeyLabel(p.key)} count={p.count} />
            ))}
          </div>
        )}
      </header>

      {job && <JobBar job={job} limitSecs={meta.run_timeout_secs} />}
      {notice && <NoticeBar notice={notice} onClose={() => setNotice(null)} />}

      <AnalysisPanel run={data} loading={loading} errors={errors} onGenerate={generate} />
      {data.changes && (
        <ChangesPanel changes={data.changes} currency={data.stats?.currency ?? null}
          onOpen={(id) => setOpen(data.products.find((p) => p.product_id === id) ?? null)} />
      )}
      {data.stats && <Metrics stats={data.stats} />}
      {!platform && <PlatformCompare stats={data.platform_stats} />}
      {data.positioning && <PositionCard pos={data.positioning} currency={data.stats?.currency ?? null} />}

      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-zinc-500">Göster:</span>
        <Tab active={onlyLatest} onClick={() => setOnlyLatest(true)} label="Son taramalarda olanlar" count={data.products.filter((p) => p.in_latest).length} />
        <Tab active={!onlyLatest} onClick={() => setOnlyLatest(false)} label="Bu konuda görülen tüm ürünler" count={data.products.length} />
      </div>
      <ProductGrid key={`${topicId}-${platform}`} topicId={topicId} products={shown} content={data.content}
        changes={data.changes?.per_product} supportsReviews={supportsReviews} deepening={!!job}
        onOpen={setOpen} onDeepen={deepen} onExclude={exclude} />
      {data.stats && <Charts stats={data.stats} products={shown} />}

      <ExcludedList data={data} onRestore={restore} />
      <RunHistory data={data} onDeleted={(topicDeleted, text) => {
        onTopicsChanged()
        if (topicDeleted) navigate('/', { replace: true })
        else {
          setNotice({ tone: 'success', text })
          load()
        }
      }} />
      {!readOnly && (
        <TopicSettings data={data} topics={topics} onChanged={(target) => {
          onTopicsChanged()
          if (target && target !== topicId) navigate(`/konu/${target}`)
          else load()
        }} />
      )}

      {open && <ProductModal product={open} content={data.content} onClose={closeModal} />}
    </div>
  )
}

function Tab({ active, onClick, label, count }: { active: boolean; onClick: () => void; label: string; count?: number }) {
  return (
    <button type="button" onClick={onClick}
      className={`rounded-lg border px-3 py-1.5 text-sm transition ${active
        ? 'border-indigo-500 bg-indigo-50 font-medium text-indigo-900 dark:bg-indigo-500/10 dark:text-indigo-100'
        : 'border-zinc-200 hover:bg-zinc-50 dark:border-zinc-800 dark:hover:bg-zinc-800/60'}`}>
      {label}{count != null && <span className="ml-1.5 text-zinc-500">{count}</span>}
    </button>
  )
}

function runPlatform(r: TopicDetail['runs'][number]): string {
  if (r.actor === 'generic' && r.markets?.length) return r.markets.map((m) => platform(m)).join(', ')
  return platformKeyLabel(r.actor)
}

function RunHistory({ data, onDeleted }: { data: TopicDetail; onDeleted: (topicDeleted: boolean, text: string) => void }) {
  const { readOnly } = useSession()
  const [openList, setOpenList] = useState(false)
  const [preview, setPreview] = useState<DeletePreview | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function ask(runId: number) {
    setError(null)
    try {
      setPreview(await api.deletePreview(runId))
    } catch (e) {
      setError((e as Error).message)
    }
  }

  async function confirm() {
    if (!preview) return
    setBusy(true)
    try {
      const res = await api.deleteRun(preview.run_id)
      setPreview(null)
      onDeleted(res.topic_deleted, `Tarama silindi: ${res.label} · ${res.products_removed_from_topic} ürün konudan kaldırıldı.`)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card p-5">
      <button type="button" className="flex w-full items-center justify-between text-left" onClick={() => setOpenList(!openList)}>
        <h2 className="text-sm font-semibold">Tarama geçmişi ({data.runs.length})</h2>
        <span className="text-xs text-zinc-500">{openList ? 'Gizle' : readOnly ? 'Göster' : 'Göster · yanlış taramayı buradan silebilirsin'}</span>
      </button>
      {openList && (
        <>
          {error && <p className="mt-2 text-sm text-rose-600">{error}</p>}
          <ul className="mt-3 divide-y divide-zinc-100 text-sm dark:divide-zinc-800">
            {data.runs.map((r) => (
              <li key={r.id} className="py-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    {dateTime(r.created_at)} · <span className="font-medium">{r.label}</span> · {runPlatform(r)}
                    {r.latest && <span className="chip ml-2 bg-indigo-50 text-indigo-700 dark:bg-indigo-500/10 dark:text-indigo-300">güncel</span>}
                    {r.mock && <span className="chip ml-1 bg-amber-100 text-amber-800">test</span>}
                    {r.timed_out && <span className="chip ml-1 bg-amber-100 text-amber-800">süre sınırı</span>}
                  </span>
                  <span className="flex items-center gap-3 text-zinc-500">
                    {r.product_count} ürün · <span className={r.new_count ? 'text-emerald-600 dark:text-emerald-400' : ''}>{r.new_count} yeni</span> · {relative(r.created_at)}
                    {!readOnly && (
                      <button type="button" className="text-xs text-rose-600 hover:underline dark:text-rose-400"
                        disabled={busy} onClick={() => ask(r.id)}>Sil</button>
                    )}
                  </span>
                </div>
                {preview?.run_id === r.id && (
                  <div className="mt-2 rounded-lg border border-rose-300 bg-rose-50/60 px-3 py-2 text-sm dark:border-rose-500/40 dark:bg-rose-500/10">
                    <p className="font-medium">Bu tarama kalıcı olarak silinecek, geri alınamaz.</p>
                    <ul className="mt-1 list-inside list-disc text-xs text-zinc-700 dark:text-zinc-300">
                      <li>{preview.products_removed_from_topic} ürün konudan kaldırılacak{preview.products_kept ? `, ${preview.products_kept} ürün başka taramalarda da göründüğü için kalacak (sadece bu taramadaki kaydı silinir)` : ''}</li>
                      <li>{preview.snapshots} fiyat kaydı{preview.content ? `, ${preview.content} yorum/soru-cevap` : ''} silinecek</li>
                      {preview.key_removed && <li>"{preview.label}" araması konudan çıkacak</li>}
                      {preview.topic_deleted && <li>Konuda başka tarama kalmadığı için konu da silinecek</li>}
                      <li>Konunun AI analizleri silinecek; yeniden üretmen gerekecek</li>
                    </ul>
                    <div className="mt-2 flex gap-2">
                      <button type="button" className="btn py-1 text-xs text-rose-700 dark:text-rose-300" disabled={busy} onClick={confirm}>
                        {busy ? 'Siliniyor…' : 'Evet, sil'}
                      </button>
                      <button type="button" className="btn py-1 text-xs" onClick={() => setPreview(null)}>Vazgeç</button>
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

function ExcludedList({ data, onRestore }: { data: TopicDetail; onRestore: (ids: number[]) => void }) {
  const { readOnly } = useSession()
  const [openList, setOpenList] = useState(false)
  if (!data.excluded.length) return null
  return (
    <section className="card p-5">
      <button type="button" className="flex w-full items-center justify-between text-left" onClick={() => setOpenList(!openList)}>
        <h2 className="text-sm font-semibold">Konudan çıkarılan ürünler ({data.excluded.length})</h2>
        <span className="text-xs text-zinc-500">{openList ? 'Gizle' : 'Listede, istatistikte ve AI analizinde yer almıyorlar'}</span>
      </button>
      {openList && (
        <>
          <ul className="mt-3 divide-y divide-zinc-100 text-sm dark:divide-zinc-800">
            {data.excluded.map((p) => (
              <li key={p.product_id} className="flex items-center justify-between gap-2 py-1.5">
                <span className="truncate">{p.name} <span className="text-xs text-zinc-500">· {platform(p.marketplace)} · {money(p.price, p.currency)}</span></span>
                {!readOnly && (
                  <button type="button" className="shrink-0 text-xs text-indigo-600 hover:underline dark:text-indigo-400" onClick={() => onRestore([p.product_id])}>Geri al</button>
                )}
              </li>
            ))}
          </ul>
          {!readOnly && (
            <button type="button" className="mt-2 text-xs text-indigo-600 hover:underline dark:text-indigo-400"
              onClick={() => onRestore(data.excluded.map((p) => p.product_id))}>Tümünü geri al</button>
          )}
        </>
      )}
    </section>
  )
}

function TopicSettings({ data, topics, onChanged }: {
  data: TopicDetail
  topics: TopicSummary[]
  onChanged: (target?: number) => void
}) {
  const [openPanel, setOpenPanel] = useState(false)
  const [name, setName] = useState(data.name)
  const [error, setError] = useState<string | null>(null)
  const others = topics.filter((t) => t.id !== data.id)

  async function act(fn: () => Promise<number | undefined>) {
    setError(null)
    try {
      onChanged(await fn())
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <section className="card p-5">
      <button type="button" className="flex w-full items-center justify-between text-left" onClick={() => setOpenPanel(!openPanel)}>
        <h2 className="text-sm font-semibold">Konu ayarları</h2>
        <span className="text-xs text-zinc-500">{openPanel ? 'Gizle' : 'Adlandır, birleştir, aramaları taşı'}</span>
      </button>
      {openPanel && (
        <div className="mt-4 space-y-4 text-sm">
          {error && <p className="text-rose-600">{error}</p>}
          <div className="flex flex-wrap items-end gap-2">
            <label className="flex-1">
              <span className="label">Konu adı</span>
              <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <button type="button" className="btn" disabled={!name.trim() || name === data.name}
              onClick={() => act(async () => { await api.renameTopic(data.id, name); return undefined })}>Kaydet</button>
          </div>

          <div>
            <span className="label">Bu konudaki aramalar</span>
            <ul className="divide-y divide-zinc-100 rounded-lg border border-zinc-200 dark:divide-zinc-800 dark:border-zinc-800">
              {data.keys.map((k) => (
                <li key={k.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                  <span>{k.display} <span className="text-xs text-zinc-500">({k.kind === 'keyword' ? 'kelime' : k.kind === 'listing' ? 'kategori' : k.kind === 'mine' ? 'benim ürünüm' : 'ürün linkleri'})</span></span>
                  <select className="input w-auto py-1 text-xs" value="" aria-label={`${k.display} aramasını taşı`}
                    onChange={(e) => {
                      const v = e.target.value
                      if (!v) return
                      act(async () => (await api.moveKey(k.id, v === 'new' ? { new_name: k.display } : { target_id: Number(v) })).topic_id)
                    }}>
                    <option value="">Taşı…</option>
                    {data.keys.length > 1 && <option value="new">Ayrı konu yap</option>}
                    {others.map((t) => <option key={t.id} value={t.id}>{t.name} konusuna</option>)}
                  </select>
                </li>
              ))}
            </ul>
          </div>

          {others.length > 0 && (
            <div>
              <span className="label">Bu konuyu başka bir konuyla birleştir</span>
              <select className="input w-auto" value="" aria-label="Birleştirilecek konu"
                onChange={(e) => e.target.value && act(async () => (await api.mergeTopic(data.id, Number(e.target.value))).topic_id)}>
                <option value="">Konu seç…</option>
                {others.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </select>
              <p className="mt-1 text-[11px] text-zinc-500">Bu konunun taramaları seçtiğin konuya taşınır; bu konunun AI analizleri silinir.</p>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
