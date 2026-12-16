import { createContext, useContext } from 'react'
import type { SessionUser } from './api'

export interface Session {
  user: SessionUser
  /** Demo hesabı: tarama, AI analizi üretme, silme ve düzenleme butonları gizlenir. Asıl engel sunucuda (403). */
  readOnly: boolean
  logout: () => void
}

export const SessionContext = createContext<Session | null>(null)

export function useSession(): Session {
  const session = useContext(SessionContext)
  if (!session) throw new Error('useSession, SessionContext.Provider içinde kullanılmalı')
  return session
}
