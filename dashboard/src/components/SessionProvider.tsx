import axios from 'axios'
import { useCallback, useEffect, useState, type ReactNode } from 'react'

import { api } from '../lib/api'
import { clearSessionState, setCsrf } from '../lib/auth'
import type { Merchant } from '../lib/types'
import { SessionContext, type Session } from '../lib/session'

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<Session>({ status: 'loading', merchant: null })
  const accept = useCallback((merchant: Merchant, csrf?: string) => {
    localStorage.removeItem('take_india_access_token')
    if (csrf) setCsrf(csrf)
    setState({ status: 'authenticated', merchant })
  }, [])
  const reload = useCallback(async () => {
    try { accept((await api.get<Merchant>('/auth/me')).data) }
    catch (error) { setState({ status: axios.isAxiosError(error) && error.response?.status === 401 ? 'anonymous' : 'unavailable', merchant: null }) }
  }, [accept])
  useEffect(() => {
    clearSessionState()
    const controller = new AbortController()
    api.get<Merchant>('/auth/me', { signal: controller.signal }).then(({ data }) => { if (!controller.signal.aborted) accept(data) })
      .catch(error => { if (!controller.signal.aborted) setState({ status: axios.isAxiosError(error) && error.response?.status === 401 ? 'anonymous' : 'unavailable', merchant: null }) })
    const ended = () => { clearSessionState(); setState({ status: 'anonymous', merchant: null }) }
    const billing = () => { void reload() }
    window.addEventListener('typein:session-ended', ended)
    window.addEventListener('typein:billing-updated', billing)
    return () => { controller.abort(); window.removeEventListener('typein:session-ended', ended); window.removeEventListener('typein:billing-updated', billing) }
  }, [accept, reload])
  async function logout() {
    await api.post('/auth/logout')
    clearSessionState(); setState({ status: 'anonymous', merchant: null })
  }
  return <SessionContext.Provider value={{ ...state, accept, reload, logout }}>{children}</SessionContext.Provider>
}
