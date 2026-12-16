import { useCallback, useEffect, useMemo, useState } from 'react'
import { Navigate, NavLink, Route, Routes, useParams } from 'react-router-dom'
import { api, authApi, type SessionUser, UNAUTHORIZED_EVENT } from './api'
import { platformKeyLabel, relative } from './format'
import { LoginPage } from './pages/LoginPage'
import { NewScanPage } from './pages/NewScanPage'
import { TopicPage } from './pages/TopicPage'
import { SessionContext, useSession } from './session'
import type { Meta, TopicSummary } from './types'

/** Önce oturumu sorar: yoksa giriş ekranı, varsa uygulama. */
export default function App() {
  // undefined = henüz sorulmadı, null = oturum yok
  const [user, setUser] = useState<SessionUser | null | undefined>(undefined)

  useEffect(() => {
    authApi.me().then(setUser).catch(() => setUser(null))
    const onUnauthorized = () => setUser(null)
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [])

  const logout = useCallback(() => {
    authApi.logout().finally(() => setUser(null))
  }, [])

  const session = useMemo(
    () => (user ? { user, readOnly: user.role !== 'admin', logout } : null),
    [user, logout],
  )

  if (user === undefined) {
    return <div className="grid min-h-screen place-items-center"><div className="skeleton h-10 w-48" /></div>
  }
  if (!session) return <LoginPage onLogin={setUser} />
  return (
    <SessionContext.Provider value={session}>
      <Workspace />
    </SessionContext.Provider>
  )
}

function Workspace() {
  const { readOnly } = useSession()
  const [meta, setMeta] = useState<Meta | null>(null)
  const [metaError, setMetaError] = useState<string | null>(null)
  const [topics, setTopics] = useState<TopicSummary[] | null>(null)

  const refreshTopics = useCallback(() => api.topics().then(setTopics).catch(() => setTopics([])), [])

  useEffect(() => {
    api.meta().then(setMeta).catch((e: Error) => setMetaError(e.message))
    refreshTopics()
  }, [refreshTopics])

  return (
    <div className="flex min-h-screen">
      <Sidebar topics={topics} />
      <main className="min-w-0 flex-1 px-4 py-6 md:px-8">
        <div className="mx-auto max-w-7xl">
          {readOnly && (
            <div className="mb-4 rounded-lg border border-amber-300 bg-amber-50 px-4 py-2.5 text-sm text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200">
              <b>Demo modu.</b> Gerçek taramaları, fiyat değişimlerini ve AI analizlerini inceleyebilirsin.
              Yeni tarama, analiz üretme ve silme kapalı.
            </div>
          )}
          {metaError && (
            <div className="card mb-4 border-rose-300 p-4 text-sm text-rose-700 dark:text-rose-300">
              API'ye ulaşılamadı ({metaError}). Backend'i başlat: <code>uvicorn api:app --port 8000</code>
            </div>
          )}
          {meta && topics && (
            <Routes>
              <Route path="/" element={
                topics.length ? <Navigate to={`/konu/${topics[0].id}`} replace />
                  : readOnly ? <p className="card p-5 text-sm text-zinc-500">Henüz gösterilecek konu yok.</p>
                    : <Navigate to="/yeni" replace />
              } />
              <Route path="/yeni" element={readOnly ? <Navigate to="/" replace /> : <NewScanPage meta={meta} onTopicsChanged={refreshTopics} />} />
              <Route path="/konu/:id" element={<TopicRoute meta={meta} topics={topics} onTopicsChanged={refreshTopics} />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          )}
        </div>
      </main>
    </div>
  )
}

function TopicRoute(props: { meta: Meta; topics: TopicSummary[]; onTopicsChanged: () => void }) {
  const { id } = useParams()
  return <TopicPage key={id} topicId={Number(id)} {...props} />
}

function Sidebar({ topics }: { topics: TopicSummary[] | null }) {
  const { user, readOnly, logout } = useSession()
  const [openMobile, setOpenMobile] = useState(false)
  return (
    <>
      <button type="button" className="btn fixed left-3 top-3 z-40 md:hidden" onClick={() => setOpenMobile(!openMobile)} aria-label="Menü">☰</button>
      <aside className={`${openMobile ? 'flex' : 'hidden'} fixed inset-y-0 left-0 z-30 w-64 flex-col border-r border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900 md:sticky md:top-0 md:flex md:h-screen`}>
        <div className="mb-4 pl-10 md:pl-0">
          <p className="text-lg font-bold tracking-tight">Seller<span className="text-indigo-600">Booster</span></p>
          <p className="text-[11px] text-zinc-500">Pazar yeri istihbaratı</p>
        </div>
        {!readOnly && (
          <NavLink to="/yeni" onClick={() => setOpenMobile(false)}
            className={({ isActive }) => `btn-primary mb-4 w-full ${isActive ? 'ring-2 ring-indigo-300' : ''}`}>
            + Yeni tarama
          </NavLink>
        )}
        <p className="mb-1.5 text-[11px] font-medium uppercase tracking-wide text-zinc-500">Konular</p>
        <nav className="-mx-1 flex-1 space-y-0.5 overflow-y-auto">
          {topics === null && <div className="skeleton mx-1 h-12" />}
          {topics?.length === 0 && (
            <p className="px-1 text-xs text-zinc-500">{readOnly ? 'Henüz konu yok.' : 'Henüz konu yok. İlk taramanı yap.'}</p>
          )}
          {topics?.map((t) => (
            <NavLink key={t.id} to={`/konu/${t.id}`} onClick={() => setOpenMobile(false)}
              className={({ isActive }) => `block rounded-lg px-2.5 py-2 transition ${isActive
                ? 'bg-indigo-50 text-indigo-900 dark:bg-indigo-500/10 dark:text-indigo-100'
                : 'hover:bg-zinc-100 dark:hover:bg-zinc-800'}`}>
              <p className="truncate text-sm font-medium">
                {t.name}
                {t.mock && <span className="chip ml-1.5 bg-amber-100 align-middle text-amber-800">test</span>}
              </p>
              <p className="truncate text-[11px] text-zinc-500">
                {t.product_count} ürün · {t.platforms.map(platformKeyLabel).join(', ')} · {relative(t.last_scan)}
              </p>
            </NavLink>
          ))}
        </nav>
        <div className="mt-3 flex items-center justify-between gap-2 border-t border-zinc-200 pt-3 dark:border-zinc-800">
          <div className="min-w-0">
            <p className="truncate text-sm font-medium">{readOnly ? 'Demo' : user.username}</p>
            <p className="text-[11px] text-zinc-500">{readOnly ? 'Salt okunur' : 'Admin'}</p>
          </div>
          <button type="button" className="btn py-1.5 text-xs" onClick={logout}>Çıkış</button>
        </div>
      </aside>
    </>
  )
}
