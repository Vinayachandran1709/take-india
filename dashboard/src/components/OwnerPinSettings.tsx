import { useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import { useSession } from '../lib/session'
import { useOnline } from '../lib/connection'

export function OwnerPinSettings({ configured }: { configured: boolean }) {
  const { reload } = useSession()
  const online = useOnline()
  const [mode, setMode] = useState<'set' | 'remove'>()
  const [hasPin, setHasPin] = useState(configured)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !online) return
    const form = event.currentTarget
    const values = new FormData(form)
    form.reset()
    setBusy(true); setError(''); setMessage('')
    try {
      const { data } = await api.put<{ configured: boolean }>('/auth/pin', {
        password: values.get('password'), pin: mode === 'remove' ? null : values.get('pin'),
      })
      setHasPin(data.configured)
      setMode(undefined)
      setMessage(data.configured ? 'Owner PIN saved.' : 'Owner PIN removed.')
      await reload()
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }

  async function lock() {
    if (busy || !online) return
    setBusy(true); setError('')
    try {
      await api.post('/auth/pin/lock')
      // Leave settings before rendering any cached settings on this phone again.
      window.location.replace('/dashboard')
    } catch (failure) { setError(errorMessage(failure)); setBusy(false) }
  }

  return <section className="panel mt-6"><h2>Owner PIN</h2>
    <p className="mt-2">Use a PIN to protect settings on shared phones.</p>
    {!mode && <div className="mt-3 grid gap-2 sm:flex">
      <button className="primary" disabled={!online || busy} onClick={() => { setMode('set'); setMessage('') }}>{hasPin ? 'Change PIN' : 'Set PIN'}</button>
      {hasPin && <button className="secondary" disabled={!online || busy} onClick={() => void lock()}>Lock now</button>}
    </div>}
    {!mode && hasPin && <button className="mt-3 block min-h-11 underline" disabled={!online || busy} onClick={() => { setMode('remove'); setMessage('') }}>Remove PIN</button>}
    {mode && <form onSubmit={event => void save(event)} className="mt-3 grid gap-3">
      <label>Account password<input required name="password" type="password" autoComplete="current-password"/></label>
      {mode === 'set' && <label>New PIN<input required name="pin" type="password" inputMode="numeric" pattern="[0-9]{4}" maxLength={4} autoComplete="off"/></label>}
      <button className="primary" disabled={!online || busy}>{busy ? 'Saving…' : mode === 'remove' ? 'Remove PIN' : 'Save PIN'}</button>
      <button className="secondary" type="button" disabled={busy} onClick={() => { setMode(undefined); setError('') }}>Cancel</button>
    </form>}
    {error && <p role="alert" className="mt-3 text-red-700">{error}</p>}
    {message && <p role="status" className="owner-save-status">{message}</p>}
  </section>
}
