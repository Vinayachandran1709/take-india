import { isAxiosError } from 'axios'
import { useCallback, useEffect, useState } from 'react'

import { api, errorMessage } from './api'
import { useOnline } from './connection'
import { fetchDashboardQuery, queryGeneration, queryTenant, readDashboardQuery, subscribeDashboardQueries } from './dashboard-cache'
import { useSession } from './session'

type View<T> = { key: string; data: T | undefined; error: string; errorStatus?: number; refreshing: boolean; savedAt?: number }

export function useDashboardQuery<T>(url: string, params?: Record<string, unknown>, enabled = true) {
  const { merchant } = useSession()
  const owner = merchant?.id ?? ''
  const online = useOnline()
  const serialized = JSON.stringify(params ?? {})
  const key = JSON.stringify([owner, url, serialized])
  const [view, setView] = useState<View<T>>({ key: '', data: undefined, error: '', refreshing: true })
  const [revision, setRevision] = useState(0)
  const reload = useCallback(() => setRevision(value => value + 1), [])
  const cached = readDashboardQuery<T>(owner, key)
  const current = view.key === key && owner === queryTenant() ? view : undefined
  const data = current?.data ?? cached

  useEffect(() => {
    let active = true
    const refresh = async () => {
      if (!enabled || !online || !owner || owner !== queryTenant()) return
      const stamp = queryGeneration()
      setView(previous => ({ key, data: previous.key === key ? previous.data : readDashboardQuery<T>(owner, key), savedAt: previous.key === key ? previous.savedAt : undefined, error: '', refreshing: true }))
      try {
        const value = await fetchDashboardQuery(owner, key, async () =>
          (await api.get<T>(url, { params: JSON.parse(serialized) })).data)
        if (active && queryGeneration() === stamp && owner === queryTenant()) setView({ key, data: value, savedAt: Date.now(), error: '', refreshing: false })
      } catch (error) {
        if (active && queryGeneration() === stamp && owner === queryTenant()) setView(previous => ({ key,
          data: previous.key === key ? previous.data : undefined, error: errorMessage(error),
          savedAt: previous.key === key ? previous.savedAt : undefined,
          errorStatus: isAxiosError(error) ? error.response?.status : undefined, refreshing: false }))
      }
    }
    void refresh()
    const unsubscribe = subscribeDashboardQueries(() => { void refresh() })
    const focus = () => { void refresh() }
    window.addEventListener('focus', focus)
    return () => { active = false; unsubscribe(); window.removeEventListener('focus', focus) }
  }, [owner, key, url, serialized, revision, enabled, online])
  return { data, loading: data === undefined && (current?.refreshing ?? true),
    refreshing: current?.refreshing ?? true, error: current?.error ?? '', errorStatus: current?.errorStatus, savedAt: current?.savedAt, reload }
}
