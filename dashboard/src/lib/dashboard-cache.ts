// Browser memory only: bounded, short-lived and discarded on every identity boundary.
const LIMIT = 32
const MAX_AGE = 60_000
let tenant = ''
let generation = 0
let identity = 0
const values = new Map<string, { data: unknown; saved: number }>()
const pending = new Map<string, Promise<unknown>>()
const listeners = new Set<() => void>()

export function queryGeneration() { return generation }
export function queryIdentity() { return identity }
export function queryTenant() { return tenant }
export function invalidateDashboardQueries() {
  generation++
  values.clear()
  pending.clear()
  for (const listener of listeners) listener()
}
export function setQueryTenant(next: string) {
  if (tenant === next) return
  identity++
  tenant = next
  invalidateDashboardQueries()
}
export function clearDashboardQueries() { identity++; tenant = ''; invalidateDashboardQueries() }
export function subscribeDashboardQueries(listener: () => void) {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}
export function readDashboardQuery<T>(owner: string, key: string, now = Date.now()): T | undefined {
  if (!owner || owner !== tenant) return undefined
  const value = values.get(key)
  if (!value || now - value.saved >= MAX_AGE) { values.delete(key); return undefined }
  values.delete(key); values.set(key, value)
  return value.data as T
}
export async function fetchDashboardQuery<T>(owner: string, key: string, load: () => Promise<T>): Promise<T> {
  const stamp = generation
  if (!owner || owner !== tenant) throw new Error('Session changed')
  const existing = pending.get(key)
  if (existing) return existing as Promise<T>
  const promise = load().then(data => {
    if (tenant === owner && generation === stamp) {
      values.delete(key); values.set(key, { data, saved: Date.now() })
      while (values.size > LIMIT) values.delete(values.keys().next().value!)
    }
    return data
  }).finally(() => { if (pending.get(key) === promise) pending.delete(key) })
  pending.set(key, promise)
  return promise
}
