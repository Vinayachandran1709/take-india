import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { HelpButton } from '../components/HelpButton'
import { api, errorMessage } from '../lib/api'
import { useSession } from '../lib/session'

export function VerifyEmailPage() {
  const [token, setToken] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('token') ?? '')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState('')
  const { reload } = useSession()
  useEffect(() => {
    const captureLink = () => {
      if (!window.location.hash) return
      const next = new URLSearchParams(window.location.hash.slice(1)).get('token') ?? ''
      window.history.replaceState(null, '', window.location.pathname + window.location.search)
      setToken(next)
      setDone(false)
      setError('')
    }
    captureLink()
    window.addEventListener('hashchange', captureLink)
    return () => window.removeEventListener('hashchange', captureLink)
  }, [])

  async function confirm() {
    setBusy(true)
    setError('')
    try {
      await api.post('/auth/verify-email', { token })
      setToken('')
      setDone(true)
      void reload()
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  return <main className="flex min-h-svh items-center justify-center bg-[#f4f7f5] px-5 py-10">
    <section className="panel w-full max-w-md">
      <div className="mb-3 flex justify-end"><HelpButton/></div>
      <h1 className="text-3xl font-bold">Confirm email</h1>
      {done ? <>
        <p role="status" className="mt-4">Email confirmed.</p>
        <Link className="mt-4 inline-flex min-h-11 items-center underline" to="/dashboard">Open dashboard</Link>
      </> : <button className="primary mt-4 min-h-11" disabled={busy || !token} onClick={() => void confirm()}>Confirm email</button>}
      {!token && !done && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-4 text-red-700">This link is invalid or expired. Request another one from Settings.</p>}
      {error && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-4 text-red-700">{error}</p>}
    </section>
  </main>
}
