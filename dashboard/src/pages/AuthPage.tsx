import { ArrowRight, LockKeyhole, Sparkles } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'

import { HelpButton } from '../components/HelpButton'
import { useSession } from '../lib/session'
import { api, errorMessage } from '../lib/api'
import { referral } from '../lib/referral'
import type { Merchant } from '../lib/types'

const trialDays = 14

export function AuthPage({ mode }: { mode: 'login' | 'signup' }) {
  const session = useSession()
  const navigate = useNavigate()
  const location = useLocation()
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const partner = mode === 'signup' ? referral() : null
  const from = (location.state as { from?: string } | null)?.from
  const destination = typeof from === 'string' && from.startsWith('/dashboard') ? from : '/dashboard'
  if (session.status === 'loading') return <p role="status" className="p-8">Checking sign-in…</p>
  if (session.status === 'authenticated') return <Navigate to={session.merchant?.onboarding_status === 'complete' ? destination : '/onboarding'} replace />

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setSubmitting(true); setError('')
    try {
      const { data } = await api.post<{ merchant: Merchant; csrf_token: string }>(`/auth/${mode}`, {
        email: form.get('email'), password: form.get('password'),
        ...(partner && { referral_code: partner.code, referral_captured_at: partner.seen }),
      })
      session.accept(data.merchant, data.csrf_token)
      navigate(data.merchant.onboarding_status === 'complete' ? destination : '/onboarding', { replace: true })
    } catch (error) { setError(errorMessage(error)) }
    finally { setSubmitting(false) }
  }

  return <main className="grid min-h-svh bg-[#f4f7f5] lg:grid-cols-[1.05fr_0.95fr]">
    <section className="hidden bg-[#123c2d] p-14 text-white lg:flex lg:flex-col lg:justify-between">
      <div className="flex items-center gap-3 text-lg font-bold"><span className="grid size-11 place-items-center rounded-2xl bg-[#f2a92f] text-[#123c2d]"><Sparkles size={21} /></span>typein</div>
      <div className="max-w-xl"><p className="mb-5 text-sm font-semibold uppercase tracking-[0.2em] text-[#9bd0b8]">Your booking workspace</p><h1 className="text-5xl font-bold leading-[1.08] tracking-[-0.04em]">One place for your services, classes and bookings.</h1><p className="mt-6 text-lg leading-8 text-[#c8ded3]">Give customers a booking link and manage the day's schedule.</p></div>
      <p className="text-sm text-[#9bd0b8]">{trialDays} days free · No card needed · Then ₹1,999/month</p>
    </section>
    <section className="flex items-center justify-center px-5 py-10 sm:px-10"><div className="w-full max-w-md rounded-3xl border border-[#dce4df] bg-white p-7 shadow-[0_24px_80px_rgba(18,60,45,0.09)] sm:p-9">
      <div className="mb-5 flex items-center justify-between"><span className="grid size-12 place-items-center rounded-2xl bg-[#edf6f1] text-[#176848]"><LockKeyhole size={21} /></span><HelpButton/></div>
      <h2 className="text-3xl font-bold tracking-[-0.035em]">{mode === 'login' ? 'Welcome back' : 'Create your typein account'}</h2>
      <p className="mt-2 text-sm leading-6 text-[#66736c]">{mode === 'login' ? 'Sign in to manage your bookings.' : `Step 1 of 4 · Your ${trialDays}-day trial starts when you finish setup.`}</p>
      {session.status === 'unavailable' && <p role="status" className="mt-4 text-sm">Your previous sign-in could not be checked. <button className="underline" onClick={() => void session.reload()}>Try again</button> or sign in below.</p>}
      <form onSubmit={submit} className="mt-7 grid gap-4">
        <label>Email address<input required name="email" type="email" autoComplete="username" /></label>
        <label>Password<input required name="password" type="password" minLength={8} maxLength={128} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} /></label>
        {error && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        <button disabled={submitting} className="mt-2 flex h-12 items-center justify-center gap-2 rounded-xl bg-[#176848] font-semibold text-white disabled:opacity-50">{submitting ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'} <ArrowRight size={18} /></button>
        {partner && <p className="text-sm leading-6 text-[#66736c]">You came through a partner link. We share your email with our partner programme to credit them.</p>}
      </form>
      {mode === 'login' ? <><p className="mt-5 text-sm"><Link className="font-semibold text-[#176848] underline" to="/forgot-password">Forgot password?</Link></p><p className="mt-5 text-sm text-[#66736c]">New here? <Link to="/signup" className="font-semibold text-[#176848] underline">Create an account.</Link></p></> : <><p className="mt-5 text-sm text-[#66736c]">By creating an account, you agree to the <a className="underline" href="https://typein.co/terms">Terms</a> and <a className="underline" href="https://typein.co/privacy">Privacy policy</a>.</p><p className="mt-5 text-sm">Already registered? <Link className="font-semibold text-[#176848] underline" to="/login">Sign in</Link></p></>}
      <p className="mt-3 text-center text-sm"><Link className="font-semibold text-[#176848] underline" to="/demo">Explore the public demo</Link></p>
    </div></section>
  </main>
}
