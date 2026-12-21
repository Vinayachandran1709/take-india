import { useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import type { Service } from '../lib/types'
import { wholeRupeeDraft } from '../lib/money'

export function ServicePricingEditor({ service, onSaved }: { service: Service; onSaved: () => Promise<unknown> }) {
  const [demo, setDemo] = useState(service.is_free_demo)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    setBusy(true); setError('')
    try {
      await api.patch(`/services/${service.id}`, { is_free_demo: demo,
        price: demo ? '0' : values.get('price'),
        advance_token_amount: demo ? '0' : values.get('advance') })
      await onSaved()
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }
  return <form onSubmit={save} className="mt-4 grid gap-3 border-t border-[#dce4df] pt-4">
    <label className="flex items-center gap-2"><input type="checkbox" checked={demo} onChange={(event) => setDemo(event.target.checked)} />Free demo · one non-cancelled booking per phone/business</label>
    <label>Price (₹)<input key={service.price} name="price" required type="text" inputMode="numeric" pattern="[0-9]+" disabled={demo} defaultValue={wholeRupeeDraft(service.price)} /></label>
    <label>Direct UPI advance (₹)<input key={service.advance_token_amount} name="advance" required type="text" inputMode="numeric" pattern="[0-9]+" disabled={demo} defaultValue={wholeRupeeDraft(service.advance_token_amount)} /></label>
    {demo && <p className="text-sm">Price and advance are forced to ₹0. Existing booking demo eligibility is retained.</p>}
    <button className="secondary" disabled={busy}>{busy ? 'Saving…' : 'Save price and demo setting'}</button>
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
  </form>
}
