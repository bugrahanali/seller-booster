import { dateTime, PRIORITY_CLASS, PRIORITY_LABEL } from '../format'
import { useSession } from '../session'
import type { Action, Analyses, AnalysisKind, Content, MarketAnalysis, Positioning as PositionData, PositioningAnalysis, ReviewAnalysis } from '../types'

interface Props {
  run: { analyses: Analyses; positioning: PositionData | null; content: Content[] }
  loading: Partial<Record<AnalysisKind, boolean>>
  errors: Partial<Record<AnalysisKind, string>>
  onGenerate: (kind: AnalysisKind) => void
}

export function AnalysisPanel({ run, loading, errors, onGenerate }: Props) {
  const reviewCount = run.content.filter((c) => c.kind === 'review').length
  return (
    <section className="space-y-3">
      <Block
        title="Pazar analizi"
        subtitle="Kıdemli pazarlama stratejisti gözüyle"
        createdAt={run.analyses.market?.created_at}
        loading={loading.market}
        error={errors.market}
        onGenerate={() => onGenerate('market')}
      >
        {run.analyses.market && <Market data={run.analyses.market.data} />}
      </Block>

      {run.positioning && (
        <Block
          title="Konumlandırma"
          subtitle="Senin ürünün rakiplerine göre"
          createdAt={run.analyses.positioning?.created_at}
          loading={loading.positioning}
          error={errors.positioning}
          onGenerate={() => onGenerate('positioning')}
        >
          {run.analyses.positioning && <Positioning data={run.analyses.positioning.data} />}
        </Block>
      )}

      <Block
        title="Yorum madenciliği"
        subtitle={reviewCount ? `${reviewCount} yorum üzerinden` : 'Önce aşağıdan ürün seçip yorumlarını çek'}
        createdAt={run.analyses.reviews?.created_at}
        loading={loading.reviews}
        error={errors.reviews}
        disabled={!reviewCount}
        onGenerate={() => onGenerate('reviews')}
      >
        {run.analyses.reviews && <Reviews data={run.analyses.reviews.data} />}
      </Block>
    </section>
  )
}

function Block(props: {
  title: string
  subtitle: string
  createdAt?: string
  loading?: boolean
  error?: string
  disabled?: boolean
  onGenerate: () => void
  children: React.ReactNode
}) {
  const { title, subtitle, createdAt, loading, error, disabled, onGenerate, children } = props
  const { readOnly } = useSession()
  const has = !!children && !loading
  return (
    <div className="card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-100 px-5 py-3 dark:border-zinc-800">
        <div className="flex items-center gap-2">
          <span className="grid h-7 w-7 place-items-center rounded-md bg-indigo-600 text-xs font-bold text-white">AI</span>
          <div>
            <h2 className="text-sm font-semibold">{title}</h2>
            <p className="text-[11px] text-zinc-500">
              {subtitle}
              {createdAt && ` · ${dateTime(createdAt)}`}
            </p>
          </div>
        </div>
        {!readOnly && (
          <button type="button" className="btn py-1.5 text-xs" disabled={loading || disabled} onClick={onGenerate}>
            {loading ? 'Hazırlanıyor…' : has ? 'Yeniden üret' : 'Analiz üret'}
          </button>
        )}
      </div>
      <div className="px-5 py-4">
        {error && <p className="mb-3 rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">{error}</p>}
        {loading ? (
          <div className="space-y-2">
            <div className="skeleton h-4 w-3/4" />
            <div className="skeleton h-4 w-full" />
            <div className="skeleton h-4 w-5/6" />
            <div className="grid gap-2 pt-2 sm:grid-cols-3">
              <div className="skeleton h-16" />
              <div className="skeleton h-16" />
              <div className="skeleton h-16" />
            </div>
          </div>
        ) : has ? (
          children
        ) : (
          !error && <p className="text-sm text-zinc-500">{readOnly ? 'Bu konu için bu analiz henüz üretilmemiş.' : 'Henüz analiz yok.'}</p>
        )}
      </div>
    </div>
  )
}

function Actions({ items }: { items: Action[] }) {
  const order = { yuksek: 0, orta: 1, dusuk: 2 }
  const sorted = [...items].sort((a, b) => order[a.oncelik] - order[b.oncelik])
  return (
    <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
      {sorted.map((a, i) => (
        <div key={i} className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
          <div className="mb-1.5 flex items-start justify-between gap-2">
            <h4 className="text-sm font-semibold leading-snug">{a.baslik}</h4>
            <span className={`chip shrink-0 ${PRIORITY_CLASS[a.oncelik]}`}>{PRIORITY_LABEL[a.oncelik]}</span>
          </div>
          <p className="text-xs text-zinc-600 dark:text-zinc-400">{a.neden}</p>
          <p className="mt-1.5 text-xs text-emerald-700 dark:text-emerald-400">→ {a.beklenen_etki}</p>
        </div>
      ))}
    </div>
  )
}

function List({ title, items, tone }: { title: string; items: string[]; tone: 'good' | 'bad' | 'neutral' }) {
  if (!items?.length) return null
  const dot = { good: 'bg-emerald-500', bad: 'bg-rose-500', neutral: 'bg-zinc-400' }[tone]
  return (
    <div>
      <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-zinc-500">{title}</h4>
      <ul className="space-y-1.5">
        {items.map((t, i) => (
          <li key={i} className="flex gap-2 text-sm">
            <span className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${dot}`} />
            <span>{t}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Market({ data }: { data: MarketAnalysis }) {
  return (
    <div className="space-y-4">
      <p className="text-[15px] leading-relaxed">{data.ozet}</p>
      <p className="rounded-lg bg-zinc-50 px-3 py-2 text-sm text-zinc-700 dark:bg-zinc-800/50 dark:text-zinc-300">
        <span className="font-semibold">Fiyat konumlandırma: </span>
        {data.fiyat_konumlandirma}
      </p>
      <div>
        <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-zinc-500">Öncelikli aksiyonlar</h4>
        <Actions items={data.aksiyonlar} />
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        <List title="Fırsatlar" items={data.firsatlar} tone="good" />
        <List title="Riskler" items={data.riskler} tone="bad" />
        <List title="Rakip gözlemleri" items={data.rakip_gozlemleri} tone="neutral" />
      </div>
      {data.veri_uyarisi && <p className="text-xs text-amber-700 dark:text-amber-400">Veri notu: {data.veri_uyarisi}</p>}
    </div>
  )
}

function Positioning({ data }: { data: PositioningAnalysis }) {
  return (
    <div className="space-y-4">
      <p className="text-[15px] leading-relaxed">{data.ozet}</p>
      <div className="rounded-lg border border-indigo-200 bg-indigo-50/60 px-4 py-3 dark:border-indigo-500/30 dark:bg-indigo-500/10">
        <p className="text-xs font-semibold uppercase tracking-wide text-indigo-700 dark:text-indigo-300">Önerilen fiyat aralığı</p>
        <p className="text-lg font-semibold">{data.fiyat_onerisi.onerilen_aralik}</p>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">{data.fiyat_onerisi.gerekce}</p>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <List title="Güçlü yönler" items={data.guclu_yonler} tone="good" />
        <List title="Zayıf yönler" items={data.zayif_yonler} tone="bad" />
      </div>
      <Actions items={data.aksiyonlar} />
    </div>
  )
}

function Reviews({ data }: { data: ReviewAnalysis }) {
  return (
    <div className="space-y-4">
      <p className="text-[15px] leading-relaxed">{data.ozet}</p>
      {data.benim_urunum_notu && (
        <p className="rounded-lg border border-indigo-200 bg-indigo-50/60 px-3 py-2 text-sm dark:border-indigo-500/30 dark:bg-indigo-500/10">
          <span className="font-semibold">Senin ürünün: </span>
          {data.benim_urunum_notu}
        </p>
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        <div>
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-zinc-500">Şikayet temaları</h4>
          <div className="space-y-2">
            {data.sikayet_temalari.map((t, i) => (
              <div key={i} className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold">{t.tema}</span>
                  <span className={`chip ${PRIORITY_CLASS[t.siklik]}`}>{PRIORITY_LABEL[t.siklik]} sıklık</span>
                </div>
                <p className="mt-1 text-sm italic text-zinc-600 dark:text-zinc-400">“{t.ornek_alinti}”</p>
                {t.ilgili_urunler?.length > 0 && <p className="mt-1 text-[11px] text-zinc-500">{t.ilgili_urunler.join(' · ')}</p>}
              </div>
            ))}
          </div>
        </div>
        <div>
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-zinc-500">Övülen özellikler</h4>
          <div className="space-y-2">
            {data.ovulen_ozellikler.map((o, i) => (
              <div key={i} className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
                <span className="text-sm font-semibold">{o.ozellik}</span>
                <p className="mt-1 text-sm italic text-zinc-600 dark:text-zinc-400">“{o.ornek_alinti}”</p>
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        <List title="Fırsatlar" items={data.firsatlar} tone="good" />
        <List title="İlan metninde vurgula" items={data.ilan_metni_onerileri} tone="neutral" />
        <List title="Ürün geliştirme" items={data.urun_gelistirme} tone="neutral" />
      </div>
    </div>
  )
}
