import type {
  AnalysisKind,
  DeletePreview,
  DeepenOptions,
  Estimate,
  Job,
  Meta,
  ScrapeForm,
  TopicChoice,
  TopicDetail,
  TopicResolution,
  TopicSummary,
} from './types'

export type SessionUser = { username: string; role: 'admin' | 'demo' }

/** Oturum düşünce (süre doldu, çıkış yapıldı) App bu olayı dinleyip giriş ekranına döner. */
export const UNAUTHORIZED_EVENT = 'sb:unauthorized'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (res.status === 401 && !path.startsWith('/auth/')) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
  if (!res.ok) {
    let message = `İstek başarısız (${res.status})`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') message = body.detail
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join(', ')
    } catch {
      /* gövde JSON değil */
    }
    throw new Error(message)
  }
  return res.json() as Promise<T>
}

const post = <T,>(path: string, body: unknown, method = 'POST') =>
  request<T>(path, { method, body: JSON.stringify(body) })

export type HistoryPoint = {
  scraped_at: string
  price: number | null
  rating: number | null
  review_count: number | null
  seller_name: string | null
  seller_id: string | null
  stock_status: string | null
  source: string
  topic: string | null
}

export const authApi = {
  me: () => request<SessionUser>('/auth/me'),
  login: (username: string, password: string) => post<SessionUser>('/auth/login', { username, password }),
  demo: () => post<SessionUser>('/auth/demo', {}),
  logout: () => post<{ ok: boolean }>('/auth/logout', {}),
}

export const api = {
  meta: () => request<Meta>('/meta'),
  estimate: (form: ScrapeForm) => post<Estimate>('/estimate', form),
  resolveTopic: (form: ScrapeForm) => post<TopicResolution>('/topics/resolve', form),
  startJob: (form: ScrapeForm, opts: { auto_analyze: boolean; force_refresh: boolean } & Partial<{ topic_id: number; new_topic_name: string }>) =>
    post<{ job?: Job; cached?: { id: number; created_at: string; topic_id: number | null } }>('/jobs', { ...form, ...opts }),
  job: (id: string) => request<Job>(`/jobs/${id}`),
  topics: () => request<TopicSummary[]>('/topics'),
  topic: (id: number, platform?: string | null) =>
    request<TopicDetail>(`/topics/${id}${platform ? `?platform=${encodeURIComponent(platform)}` : ''}`),
  renameTopic: (id: number, name: string) => post<{ ok: boolean }>(`/topics/${id}`, { name }, 'PATCH'),
  mergeTopic: (id: number, targetId: number) => post<{ topic_id: number }>(`/topics/${id}/merge`, { target_id: targetId }),
  moveKey: (keyId: number, body: { target_id?: number; new_name?: string }) =>
    post<{ topic_id: number }>(`/topic-keys/${keyId}/move`, body),
  analyze: (topicId: number, kind: AnalysisKind) => post<{ data: unknown }>(`/topics/${topicId}/analyze/${kind}`, {}),
  deepenEstimate: (topicId: number, productIds: number[], opts: DeepenOptions) =>
    post<Estimate>(`/topics/${topicId}/deepen/estimate`, { product_ids: productIds, ...opts }),
  deepen: (topicId: number, productIds: number[], opts: DeepenOptions) =>
    post<{ job: Job }>(`/topics/${topicId}/deepen`, { product_ids: productIds, ...opts }),
  refreshEstimate: (topicId: number, force = false) => post<Estimate>(`/topics/${topicId}/refresh/estimate`, { force }),
  refresh: (topicId: number, force = false) => post<{ job: Job }>(`/topics/${topicId}/refresh`, { force }),
  history: (productId: number) => request<HistoryPoint[]>(`/products/${productId}/history`),
  exclude: (topicId: number, productIds: number[]) => post<{ changed: number }>(`/topics/${topicId}/exclude`, { product_ids: productIds }),
  include: (topicId: number, productIds: number[]) => post<{ changed: number }>(`/topics/${topicId}/include`, { product_ids: productIds }),
  deletePreview: (runId: number) => request<DeletePreview>(`/runs/${runId}/delete-preview`),
  deleteRun: (runId: number) => request<DeletePreview & { products_deleted: number }>(`/runs/${runId}`, { method: 'DELETE' }),
}

export function choiceBody(choice: TopicChoice | null): Partial<{ topic_id: number; new_topic_name: string }> {
  if (!choice) return {}
  return 'topic_id' in choice ? { topic_id: choice.topic_id } : { new_topic_name: choice.new_topic_name }
}

export async function waitForJob(id: string, onUpdate: (job: Job) => void): Promise<Job> {
  for (;;) {
    const job = await api.job(id)
    onUpdate(job)
    if (job.status !== 'running') return job
    await new Promise((r) => setTimeout(r, 2000))
  }
}
