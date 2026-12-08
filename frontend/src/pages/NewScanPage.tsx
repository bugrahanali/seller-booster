import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { api, choiceBody, waitForJob } from '../api'
import { ScrapeForm } from '../components/ScrapeForm'
import { JobBar, type Notice, NoticeBar } from '../components/Status'
import { dateTime } from '../format'
import type { Job, Meta, ScrapeForm as Form, TopicChoice } from '../types'

export function NewScanPage({ meta, onTopicsChanged }: { meta: Meta; onTopicsChanged: () => void }) {
  const navigate = useNavigate()
  const location = useLocation()
  const [presetTopic, setPresetTopic] = useState<{ id: number; name: string } | null>(
    () => (location.state as { topic?: { id: number; name: string } } | null)?.topic ?? null,
  )
  const [job, setJob] = useState<Job | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)

  async function submit(form: Form, auto: boolean, topic: TopicChoice | null, force = false) {
    setNotice(null)
    try {
      const res = await api.startJob(form, { auto_analyze: auto, force_refresh: force, ...choiceBody(topic) })
      if (res.cached) {
        const cached = res.cached
        setNotice({
          tone: 'info',
          text: `Bu aramayı ${dateTime(cached.created_at)} tarihinde zaten çektin. Tekrar çekmek ücretli.`,
          actions: [
            ...(cached.topic_id ? [{ label: 'Konuyu aç', onClick: () => navigate(`/konu/${cached.topic_id}`) }] : []),
            { label: 'Yine de yenile', onClick: () => submit(form, auto, topic, true) },
          ],
        })
        return
      }
      if (!res.job) return
      setJob(res.job)
      const final = await waitForJob(res.job.id, setJob)
      if (final.status === 'done' && final.topic_id) {
        onTopicsChanged()
        const note = [final.timeout_note, final.analysis_error].filter(Boolean).join(' ')
        navigate(`/konu/${final.topic_id}`, { state: note ? { notice: note } : undefined })
      } else if (final.status === 'empty') {
        setNotice({ tone: 'error', text: final.message, actions: [{ label: 'Tekrar dene', onClick: () => submit(form, auto, topic, true) }] })
      } else {
        setNotice({ tone: 'error', text: final.error ?? final.message })
      }
    } catch (e) {
      setNotice({ tone: 'error', text: (e as Error).message })
    } finally {
      setJob(null)
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold">{presetTopic ? `Yeni tarama · ${presetTopic.name} konusuna` : "Yeni tarama"}</h1>
        <p className="text-sm text-zinc-500">{presetTopic ? "Kelimeyi ya da linki değiştir; sonuçlar bu konudaki diğer taramalarla birlikte gösterilir." : "Sonuçlar ilgili konuya eklenir; aynı ya da benzer aramalar tek konuda birikir."}</p>
      </div>
      <ScrapeForm meta={meta} busy={!!job} presetTopic={presetTopic} onClearPreset={() => setPresetTopic(null)}
        onSubmit={(f, a, t) => submit(f, a, t)} />
      {job && <JobBar job={job} limitSecs={meta.run_timeout_secs} />}
      {notice && <NoticeBar notice={notice} onClose={() => setNotice(null)} />}
    </div>
  )
}
