import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { HelpButton } from '../components/HelpButton'
import { api, errorMessage } from '../lib/api'

export function PasswordRecoveryPage({ mode }: { mode: 'forgot' | 'reset' }) {
  const [token, setToken] = useState(() => mode === 'reset' ? new URLSearchParams(window.location.hash.slice(1)).get('token') ?? '' : '')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    if (mode !== 'reset') return
    const captureLink = () => {
      if (!window.location.hash) return
      const next = new URLSearchParams(window.location.hash.slice(1)).get('token') ?? ''
      window.history.replaceState(null, '', window.location.pathname)
      setToken(next); setDone(false); setMessage(''); setError('')
    }
    captureLink()
    window.addEventListener('hashchange', captureLink)
    return () => window.removeEventListener('hashchange', captureLink)
  }, [mode])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const element = event.currentTarget
    const values = new FormData(element)
    setError(''); setMessage('')
    if (mode === 'reset' && values.get('password') !== values.get('confirm')) { setError('The passwords do not match.'); return }
    setBusy(true)
    try {
      const { data } = await api.post<{ message: string }>(`/auth/${mode === 'forgot' ? 'forgot-password' : 'reset-password'}`,
        mode === 'forgot' ? { email: values.get('email') } : { token, password: values.get('password') })
      setMessage(data.message); element.reset(); setDone(true)
      if (mode === 'reset') { setToken(''); window.dispatchEvent(new Event('typein:session-ended')) }
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }
  return <main className="flex min-h-svh items-center justify-center bg-[#f4f7f5] px-5 py-10"><section className="panel w-full max-w-md">
    <div className="mb-3 flex justify-end"><HelpButton/></div>
    <h1 className="text-3xl font-bold">{mode === 'forgot' ? 'Reset your password' : 'Choose a new password'}</h1>
    <p className="mt-3 text-sm text-[#66736c]">{mode === 'forgot' ? 'Use the email address for your typein owner account.' : 'Reset links expire in 30 minutes and work once. Signing in again will be required on your devices.'}</p>
    {mode === 'reset' && !token && !done ? <p role="alert" className="mt-4">Open the link from your reset email, or request a new one.</p> : !done && <form onSubmit={submit} className="mt-6 grid gap-4">
      {mode === 'forgot' ? <label>Email address<input name="email" type="email" required autoComplete="username" /></label> : <><label>New password<input name="password" type="password" minLength={8} maxLength={128} autoComplete="new-password" required /></label><label>Confirm new password<input name="confirm" type="password" minLength={8} maxLength={128} autoComplete="new-password" required /></label></>}
      <button className="primary" disabled={busy}>{busy ? 'Please wait…' : mode === 'forgot' ? 'Send reset instructions' : 'Save new password'}</button>
    </form>}
    {error && <p role="alert" className="mt-4 text-red-700">{error}</p>}{message && <p role="status" className="mt-4">{message}</p>}
    <p className="mt-5 text-sm"><Link className="font-semibold underline" to="/login">Back to sign in</Link></p>
    {mode === 'reset' && !done && <p className="mt-3 text-sm"><Link className="underline" to="/forgot-password">Request a new reset link</Link></p>}
  </section></main>
}
