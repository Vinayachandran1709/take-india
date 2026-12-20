import { useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import type { Merchant, Service } from '../lib/types'

export function UpiSettings({ merchant, onSaved }: { merchant: Merchant; onSaved: (merchant: Merchant) => void }) {
  const services = useDashboardQuery<Service[]>('/services')
  const requiringUpi = (services.data ?? []).filter(s => s.is_active && Number(s.advance_token_amount) > 0)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    setBusy(true); setMessage('')
    try {
      const { data } = await api.patch<Merchant>('/merchant/me', {
        retain_advance: values.has('retain'),
        upi_id: String(values.get('upi_id') ?? '').trim() || null,
        upi_payee_name: String(values.get('upi_payee_name') ?? '').trim() || null,
      })
      onSaved(data); setMessage('UPI details saved. Existing holds keep their original payment instructions.')
    } catch (error) { setMessage(errorMessage(error)) }
    finally { setBusy(false) }
  }
  return <section className="panel mt-7"><h2>Direct UPI advances</h2>
    <p className="mt-3 text-sm">Customers pay you directly. A payment claim is unverified until you confirm receipt. Refunds are handled offline.</p>
    {!!requiringUpi.length && <p className="mt-2 text-sm">Keep a valid UPI ID and payee name for {requiringUpi.map(s => s.title).join(', ')}.</p>}
    <form onSubmit={save} className="mt-4 grid gap-4 sm:grid-cols-2">
      <label>UPI ID<input name="upi_id" maxLength={255} defaultValue={merchant.upi_id ?? ''} /></label>
      <label>Payee name<input name="upi_payee_name" minLength={2} maxLength={120} defaultValue={merchant.upi_payee_name ?? ''} /></label>
      <label className="sm:col-span-2"><input type="checkbox" name="retain" defaultChecked={merchant.retain_advance} /> Retain the advance if the customer cancels. New online customers must agree before booking. Business cancellations still require refund review.</label>
      <button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save UPI details'}</button>
    </form>{message && <p role="status" className="mt-3 text-sm">{message}</p>}
  </section>
}
