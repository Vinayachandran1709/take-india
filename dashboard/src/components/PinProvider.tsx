import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'

import { api, errorMessage } from '../lib/api'
import { useOnline } from '../lib/connection'
import { queryIdentity } from '../lib/dashboard-cache'
import { registerPinGate } from '../lib/pin-gate'
import { Sheet } from './Sheet'

type Unlock = { identity: number; resolve: (allowed: boolean) => void; finished: Promise<boolean> }

function PinSheet({ request, done }: { request: Unlock; done: (allowed: boolean) => void }) {
  const [recover, setRecover] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const online = useOnline()

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !online || request.identity !== queryIdentity()) return
    const form = event.currentTarget
    const field = recover ? 'password' : 'pin'
    const value = new FormData(form).get(field)
    form.reset()
    setBusy(true)
    setError('')
    try {
      await api.post(recover ? '/auth/pin/recover' : '/auth/pin/unlock', { [field]: value })
      done(request.identity === queryIdentity())
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }

  return <Sheet title={recover ? 'Forgot PIN' : 'Owner PIN'} onClose={() => { if (!busy) done(false) }}>
    <form key={String(recover)} onSubmit={event => void submit(event)} className="grid gap-3 py-3">
      {recover ? <label>Account password<input required name="password" type="password" autoComplete="current-password"/></label>
        : <label>Owner PIN<input required name="pin" type="password" inputMode="numeric" pattern="[0-9]{4}" maxLength={4} autoComplete="off"/></label>}
      {error && <p role="alert" className="text-red-700">{error}</p>}
      <button className="primary" disabled={busy || !online}>{busy ? 'Checking…' : 'Unlock'}</button>
      <button className="secondary" type="button" disabled={busy} onClick={() => { setError(''); setRecover(!recover) }}>
        {recover ? 'Use PIN' : 'Forgot PIN'}
      </button>
    </form>
  </Sheet>
}

export function PinProvider({ children }: { children: ReactNode }) {
  const current = useRef<Unlock | undefined>(undefined)
  const [request, setRequest] = useState<Unlock>()
  useEffect(() => {
    const unregister = registerPinGate(identity => {
      if (identity !== queryIdentity()) return Promise.resolve(false)
      if (current.current?.identity === identity) return current.current.finished
      current.current?.resolve(false)
      let resolve: Unlock['resolve'] = () => {}
      const finished = new Promise<boolean>(settle => { resolve = settle })
      const next = { identity, resolve, finished }
      current.current = next
      setRequest(next)
      return finished
    })
    return () => {
      unregister()
      current.current?.resolve(false)
      current.current = undefined
    }
  }, [])

  return <>{children}{request && <PinSheet request={request} done={allowed => {
    if (current.current !== request) return
    current.current = undefined
    setRequest(undefined)
    request.resolve(allowed)
  }}/>}</>
}
