import { type FormEvent, useState } from 'react'
import { authApi, type SessionUser } from '../api'

export function LoginPage({ onLogin }: { onLogin: (user: SessionUser) => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState<'login' | 'demo' | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function run(kind: 'login' | 'demo', fn: () => Promise<SessionUser>) {
    setBusy(kind)
    setError(null)
    try {
      onLogin(await fn())
    } catch (e) {
      setError((e as Error).message)
      setBusy(null)
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    run('login', () => authApi.login(username, password))
  }

  return (
    <div className="grid min-h-screen place-items-center px-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 text-center">
          <p className="text-2xl font-bold tracking-tight">Seller<span className="text-indigo-600">Booster</span></p>
          <p className="text-sm text-zinc-500">Pazar yeri istihbaratı</p>
        </div>

        <form className="card space-y-3 p-5" onSubmit={submit}>
          <label className="block">
            <span className="label">Kullanıcı adı</span>
            <input className="input" autoComplete="username" autoFocus value={username}
              onChange={(e) => setUsername(e.target.value)} />
          </label>
          <label className="block">
            <span className="label">Şifre</span>
            <input className="input" type="password" autoComplete="current-password" value={password}
              onChange={(e) => setPassword(e.target.value)} />
          </label>

          {error && (
            <p className="rounded-md bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">{error}</p>
          )}

          <button type="submit" className="btn-primary w-full" disabled={busy !== null || !username.trim() || !password}>
            {busy === 'login' ? 'Giriş yapılıyor…' : 'Giriş yap'}
          </button>

          <div className="flex items-center gap-3 text-xs text-zinc-400">
            <span className="h-px flex-1 bg-zinc-200 dark:bg-zinc-800" />
            veya
            <span className="h-px flex-1 bg-zinc-200 dark:bg-zinc-800" />
          </div>

          <button type="button" className="btn w-full" disabled={busy !== null} onClick={() => run('demo', authApi.demo)}>
            {busy === 'demo' ? 'Açılıyor…' : 'Demo olarak gir'}
          </button>
          <p className="text-center text-[11px] leading-relaxed text-zinc-500">
            Demo salt okunurdur: gerçek taramaları, grafikleri ve AI analizlerini incelersin.
            Yeni tarama, analiz üretme ve silme kapalıdır.
          </p>
        </form>
      </div>
    </div>
  )
}
