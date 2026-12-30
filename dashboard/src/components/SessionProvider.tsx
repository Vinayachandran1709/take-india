import axios from 'axios'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'

import { api } from '../lib/api'
import { clearSessionState, setCsrf } from '../lib/auth'
import { setQueryTenant } from '../lib/dashboard-cache'
import type { Merchant } from '../lib/types'
import { SessionContext, type Session } from '../lib/session'

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<Session>({ status: 'loading', merchant: null })
  const identityVersion = useRef(0)
  const accept = useCallback((merchant: Merchant, csrf?: string) => {
    identityVersion.current++
    setQueryTenant(merchant.id)
    localStorage.removeItem('take_india_access_token')
    if (csrf) setCsrf(csrf)
    setState({ status: 'authenticated', merchant })
  }, [])
  const reload = useCallback(async () => {
    const version = identityVersion.current
    if (!navigator.onLine) return
    try {
      const { data } = await api.get<Merchant>('/auth/me')
      if (identityVersion.current === version) accept(data)
    } catch (error) {
      if (identityVersion.current !== version) return
      const status = axios.isAxiosError(error) ? error.response?.status : undefined
      if (status !== 401 && status !== 403) {
        // A server or network problem is not a sign-out: keep the open page and its form.
        setState(current => current.status === 'authenticated' ? current : { status: 'unavailable', merchant: null })
        return
      }
      clearSessionState()
      setState({ status: status === 401 ? 'anonymous' : 'unavailable', merchant: null })
    }
  }, [accept])
  useEffect(() => {
    clearSessionState()
    const version = identityVersion.current
    const controller = new AbortController()
    api.get<Merchant>('/auth/me', { signal: controller.signal }).then(({ data }) => { if (!controller.signal.aborted && identityVersion.current === version) accept(data) })
      .catch(error => { if (!controller.signal.aborted && identityVersion.current === version) setState({ status: axios.isAxiosError(error) && error.response?.status === 401 ? 'anonymous' : 'unavailable', merchant: null }) })
    const ended = () => { identityVersion.current++; clearSessionState(); setState({ status: 'anonymous', merchant: null }) }
    const billing = () => { void reload() }
    window.addEventListener('typein:session-ended', ended)
    window.addEventListener('typein:billing-updated', billing)
    window.addEventListener('typein:subscription-required', billing)
    window.addEventListener('focus', billing)
    window.addEventListener('online', billing)
    return () => { controller.abort(); window.removeEventListener('typein:session-ended', ended); window.removeEventListener('typein:billing-updated', billing); window.removeEventListener('typein:subscription-required', billing); window.removeEventListener('focus', billing); window.removeEventListener('online', billing) }
  }, [accept, reload])
  async function logout() {
    identityVersion.current++
    await api.post('/auth/logout')
    clearSessionState(); setState({ status: 'anonymous', merchant: null })
  }
  return <SessionContext.Provider value={{ ...state, accept, reload, logout }}>{children}</SessionContext.Provider>
}
