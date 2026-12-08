import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts'
import { compact, money, num } from '../format'
import type { MarketStats, Product } from '../types'

const AXIS = { fontSize: 11, fill: '#a1a1aa' }
const GRID = '#a1a1aa33'
const ACCENT = '#6366f1'
const MINE = '#f43f5e'

const tooltipStyle = {
  contentStyle: { borderRadius: 8, border: '1px solid #e4e4e7', fontSize: 12 },
}

export function Charts({ stats, products }: { stats: MarketStats; products: Product[] }) {
  const cur = stats.currency
  const bins = stats.price_bins.map((b) => ({ ...b, label: compact(b.from) }))
  const points = products
    .filter((p) => p.price != null && p.rating != null)
    .map((p) => ({ x: p.price!, y: p.rating!, z: p.review_count ?? 1, name: p.name, mine: p.is_mine }))
  const brands = stats.brands.filter((b) => b.avg_price != null).slice(0, 8)

  return (
    <section className="grid gap-3 lg:grid-cols-3">
      <ChartCard title="Fiyat dağılımı" sub="Kaç ürün hangi fiyat bandında">
        <BarChart data={bins} margin={{ top: 4, right: 4, bottom: 0, left: -20 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={false} />
          <YAxis allowDecimals={false} tick={AXIS} tickLine={false} axisLine={false} />
          <Tooltip {...tooltipStyle} cursor={{ fill: '#6366f115' }}
            labelFormatter={(_, p) => (p?.[0] ? `${money(p[0].payload.from, cur)} – ${money(p[0].payload.to, cur)}` : '')}
            formatter={(v) => [`${v} ürün`, '']} />
          <Bar dataKey="count" fill={ACCENT} radius={[4, 4, 0, 0]} />
        </BarChart>
      </ChartCard>

      <ChartCard title="Puan ve fiyat" sub={`Nokta büyüklüğü = yorum sayısı${stats.price_rating_corr != null ? ` · korelasyon ${num(stats.price_rating_corr, 2)}` : ''}`}>
        <ScatterChart margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
          <CartesianGrid stroke={GRID} />
          <XAxis type="number" dataKey="x" name="Fiyat" tick={AXIS} tickFormatter={(v) => compact(v)} tickLine={false} axisLine={false} domain={['auto', 'auto']} />
          <YAxis type="number" dataKey="y" name="Puan" tick={AXIS} tickLine={false} axisLine={false} tickFormatter={(v) => num(v, 1)} domain={[(min: number) => Math.max(0, Math.floor(min * 2) / 2 - 0.5), 5]} />
          <ZAxis type="number" dataKey="z" range={[30, 260]} />
          <Tooltip {...tooltipStyle} cursor={{ strokeDasharray: '3 3' }}
            content={({ payload }) => {
              const d = payload?.[0]?.payload
              if (!d) return null
              return (
                <div className="max-w-56 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs shadow dark:border-zinc-700 dark:bg-zinc-900">
                  <p className="line-clamp-2 font-medium">{d.name}</p>
                  <p className="text-zinc-500">{money(d.x, cur)} · ★ {num(d.y, 2)} · {compact(d.z)} yorum</p>
                </div>
              )
            }} />
          <Scatter data={points.filter((p) => !p.mine)} fill={ACCENT} fillOpacity={0.6} />
          <Scatter data={points.filter((p) => p.mine)} fill={MINE} />
        </ScatterChart>
      </ChartCard>

      <ChartCard title="Markalar" sub="Ortalama fiyat (ürün sayısı)">
        <BarChart data={brands} layout="vertical" margin={{ top: 4, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke={GRID} horizontal={false} />
          <XAxis type="number" tick={AXIS} tickFormatter={(v) => compact(v)} tickLine={false} axisLine={false} />
          <YAxis type="category" dataKey="brand" width={90} tick={AXIS} tickLine={false} axisLine={false}
            tickFormatter={(v: string) => (v.length > 12 ? `${v.slice(0, 11)}…` : v)} />
          <Tooltip {...tooltipStyle} cursor={{ fill: '#6366f115' }}
            formatter={(v, _n, item) => [`${money(Number(v), cur)} · ${item.payload.count} ürün · ★ ${num(item.payload.avg_rating, 2)}`, '']} />
          <Bar dataKey="avg_price" fill={ACCENT} radius={[0, 4, 4, 0]} />
        </BarChart>
      </ChartCard>
    </section>
  )
}

function ChartCard({ title, sub, children }: { title: string; sub: string; children: React.ReactElement }) {
  return (
    <div className="card p-4">
      <h3 className="text-sm font-semibold">{title}</h3>
      <p className="mb-2 text-[11px] text-zinc-500">{sub}</p>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          {children}
        </ResponsiveContainer>
      </div>
    </div>
  )
}
