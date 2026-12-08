import type { Job } from '../types'

export type Notice = {
  tone: 'info' | 'error' | 'success'
  text: string
  actions?: { label: string; onClick: () => void }[]
}

export function JobBar({ job, limitSecs }: { job: Job; limitSecs?: number }) {
  return (
    <div className="card flex items-center gap-3 px-4 py-3 text-sm">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-indigo-600 border-t-transparent" />
      <span className="font-medium">{job.message}</span>
      <span className="text-zinc-500">{job.elapsed != null ? `${job.elapsed} sn` : ''}</span>
      {job.result_count != null && <span className="text-zinc-500">· {job.result_count} ürün</span>}
      <span className="ml-auto text-[11px] text-zinc-400">
        Her aktör çağrısı en fazla {limitSecs ?? 60} sn; sonra otomatik durdurulur
      </span>
    </div>
  )
}

export function NoticeBar({ notice, onClose }: { notice: Notice; onClose: () => void }) {
  const tone =
    notice.tone === 'error' ? 'border-rose-300 text-rose-700 dark:border-rose-500/40 dark:text-rose-300'
    : notice.tone === 'success' ? 'border-emerald-300 text-emerald-700 dark:border-emerald-500/40 dark:text-emerald-300'
    : 'border-indigo-300 dark:border-indigo-500/40'
  return (
    <div className={`card flex flex-wrap items-center gap-3 px-4 py-3 text-sm ${tone}`}>
      <span className="flex-1">{notice.text}</span>
      {notice.actions?.map((a) => (
        <button key={a.label} type="button" className="btn py-1.5 text-xs" onClick={a.onClick}>{a.label}</button>
      ))}
      <button type="button" className="text-zinc-400 hover:text-zinc-600" aria-label="Kapat" onClick={onClose}>✕</button>
    </div>
  )
}
