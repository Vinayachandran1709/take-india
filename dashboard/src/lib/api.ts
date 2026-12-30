import axios, { type InternalAxiosRequestConfig } from 'axios'

import { clearSessionState, getCsrf, setCsrf } from './auth'
import { invalidateDashboardQueries, queryIdentity } from './dashboard-cache'
import { requestPin } from './pin-gate'

export type ApiError = { detail?: string; error?: { code?: string; message?: string; details?: unknown } }

type RetryConfig = InternalAxiosRequestConfig & { sessionRetried?: boolean; csrfRetried?: boolean; pinRetried?: boolean; sessionIdentity?: number }
const options = { baseURL: import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1', withCredentials: true }
export const api = axios.create(options)
const sessionApi = axios.create(options)
const publicAuth = new Set(['/auth/login', '/auth/signup', '/auth/forgot-password', '/auth/reset-password'])
let refreshing: Promise<void> | null = null

async function loadCsrf() {
  const { data } = await sessionApi.get<{ csrf_token: string }>('/auth/csrf')
  setCsrf(data.csrf_token)
  return data.csrf_token
}

async function refreshSession() {
  if (!refreshing) refreshing = (async () => {
    const nonce = await loadCsrf()
    const { data } = await sessionApi.post<{ csrf_token: string }>('/auth/refresh', {}, { headers: { 'X-CSRF-Token': nonce } })
    setCsrf(data.csrf_token)
  })().finally(() => { refreshing = null })
  return refreshing
}

api.interceptors.request.use(async config => {
  const request = config as RetryConfig
  request.sessionIdentity ??= queryIdentity()
  if (!navigator.onLine && !['get', 'head', 'options'].includes(config.method ?? 'get')) {
    throw new Error('No internet. Try saving again when you are connected.')
  }
  if (!['get', 'head', 'options'].includes(config.method ?? 'get') && !publicAuth.has(config.url ?? '')) {
    config.headers['X-CSRF-Token'] = getCsrf() || await loadCsrf()
  }
  if (!publicAuth.has(config.url ?? '') && request.sessionIdentity !== queryIdentity()) throw new Error('Session changed')
  return config
})

api.interceptors.response.use(response => {
  if (!publicAuth.has(response.config.url ?? '') && (response.config as RetryConfig).sessionIdentity !== queryIdentity()) return Promise.reject(new Error('Session changed'))
  if (!['get', 'head', 'options'].includes(response.config.method ?? 'get') && !response.config.url?.startsWith('/auth/pin')) invalidateDashboardQueries()
  return response
}, async error => {
    const config = error.config as RetryConfig | undefined
    if (config && config.sessionIdentity !== queryIdentity()) return Promise.reject(new Error('Session changed'))
    const body = error.response?.data
    if (body instanceof Blob && body.type.startsWith('application/json') && body.size <= 16384) {
      try { error.response.data = JSON.parse(await body.text()) } catch { /* Keep the original error. */ }
    }
    if (config && config.sessionIdentity !== queryIdentity()) return Promise.reject(new Error('Session changed'))
    const code = error.response?.data?.error?.code
    if (config && code === 'PIN_REQUIRED' && !config.pinRetried && !config.signal?.aborted &&
        !['/auth/pin/unlock', '/auth/pin/recover', '/auth/pin/lock'].includes(config.url ?? '')) {
      config.pinRetried = true
      if (await requestPin(config.sessionIdentity ?? queryIdentity()) && config.sessionIdentity === queryIdentity()) {
        return api.request(config)
      }
    }
    if (config && code === 'CSRF_REJECTED' && !config.csrfRetried) {
      config.csrfRetried = true
      config.headers['X-CSRF-Token'] = await loadCsrf()
      if (config.sessionIdentity !== queryIdentity()) return Promise.reject(new Error('Session changed'))
      return api.request(config)
    }
    if (config && error.response?.status === 401 && !config.sessionRetried && !publicAuth.has(config.url ?? '') && config.url !== '/auth/logout') {
      config.sessionRetried = true
      try {
        await refreshSession()
        if (config.sessionIdentity !== queryIdentity()) return Promise.reject(new Error('Session changed'))
        return api.request(config)
      }
      catch (failure) {
        if (config.sessionIdentity !== queryIdentity()) return Promise.reject(new Error('Session changed'))
        if (axios.isAxiosError(failure) && failure.response?.status === 401) {
          clearSessionState(); window.dispatchEvent(new Event('typein:session-ended'))
        }
        return Promise.reject(failure)
      }
    }
    if (error.response?.status === 401 && !publicAuth.has(config?.url ?? '')) {
      clearSessionState(); window.dispatchEvent(new Event('typein:session-ended'))
    }
    if (code === 'subscription_required') {
      window.dispatchEvent(new Event('typein:subscription-required'))
      if (!window.location.pathname.startsWith('/dashboard/billing')) {
        window.location.assign('/dashboard/billing')
      }
    }
    return Promise.reject(error)
})

export function errorCode(error: unknown): string | undefined {
  return axios.isAxiosError<ApiError>(error) ? error.response?.data?.error?.code : undefined
}

export function errorMessage(error: unknown): string {
  if (axios.isAxiosError<ApiError>(error)) {
    return error.response?.data?.error?.message ??
      (typeof error.response?.data?.detail === 'string' ? error.response.data.detail : 'Something went wrong.')
  }
  if (!navigator.onLine) return 'No internet. Try again when you are connected.'
  return 'Something went wrong.'
}
