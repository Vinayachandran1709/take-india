import { useId, useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import type { Merchant, Service } from '../lib/types'

export function UpiSettings({ merchant, onSaved }: { merchant: Merchant; onSaved: (merchant: Merchant) => void }) {
  const services = useDashboardQuery<Service[]>('/services')
  const requiringUpi = (services.data ?? []).filter(s => s.is_active && Number(s.advance_token_amount) > 0)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [receivedForId, setReceivedForId] = useState('')
  const refundUntilId = useId()
  const [rule, setRule] = useState(merchant.advance_rule ?? (merchant.retain_advance ? 'KEEP' : 'REFUND_UNTIL'))
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    setBusy(true); setMessage('')
    try {
      const { data } = await api.patch<Merchant>('/merchant/me', {
        advance_rule: rule,
        advance_refund_hours: rule === 'KEEP' ? 0 : Number(values.get('refund_hours')),
        upi_id: String(values.get('upi_id') ?? '').trim() || null,
        upi_payee_name: String(values.get('upi_payee_name') ?? '').trim() || null,
      })
      onSaved(data); setMessage('UPI details saved. Existing holds keep their original payment instructions.')
    } catch (error) { setMessage(errorMessage(error)) }
    finally { setBusy(false) }
  }
  async function toggleButton(upi_button_enabled: boolean) {
    setBusy(true); setMessage('')
    try {
      const { data } = await api.patch<Merchant>('/merchant/me', { upi_button_enabled })
      onSaved(data)
      setReceivedForId('')
    } catch (error) { setMessage(errorMessage(error)) }
    finally { setBusy(false) }
  }
  const testLink = 'upi://pay?' + new URLSearchParams({
    pa: merchant.upi_id ?? '', am: '1.00', cu: 'INR', tn: 'typein test',
  })
  return <section className="panel mt-7"><h2>UPI payments</h2>
    <p className="mt-3 text-sm">Customers pay you directly. Check your bank or UPI app before you accept a payment.</p>
    {!!requiringUpi.length && <p className="mt-2 text-sm">Keep a valid UPI ID and payee name for {requiringUpi.map(s => s.title).join(', ')}.</p>}
    <form onSubmit={save} className="mt-4 grid gap-4 sm:grid-cols-2">
      <label>UPI ID<input name="upi_id" maxLength={255} defaultValue={merchant.upi_id ?? ''} /></label>
      <label>Payee name<input name="upi_payee_name" minLength={2} maxLength={120} defaultValue={merchant.upi_payee_name ?? ''} /></label>
      <fieldset className="space-y-3 sm:col-span-2">
        <legend className="font-semibold">If a customer cancels after paying</legend>
        <div className="flex min-h-11 items-start gap-2">
          <input id={refundUntilId} type="radio" name="advance_rule" className="mt-1 shrink-0"
            checked={rule === 'REFUND_UNTIL'} onChange={() => setRule('REFUND_UNTIL')} />
          <div className="text-sm font-semibold text-[#27372f]">
            <label htmlFor={refundUntilId} className="refund-rule-text">Return the money if they cancel more than</label>{' '}
            <input aria-label="Refund cutoff hours" name="refund_hours"
              className="refund-cutoff" type="number" min={0} max={720} required={rule === 'REFUND_UNTIL'}
              disabled={rule !== 'REFUND_UNTIL'} defaultValue={merchant.advance_refund_hours ?? 0} />{' '}hours before
          </div>
        </div>
        <label className="control-label flex min-h-11 items-start gap-2"><input type="radio" name="advance_rule" className="mt-1 shrink-0"
          checked={rule === 'KEEP'} onChange={() => setRule('KEEP')} />
          Do not return the money. They can still move the booking.</label>
        <p className="text-sm">If you cancel, you must return the money or agree on a new time.</p>
      </fieldset>
      <button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save UPI details'}</button>
    </form>
    <div className="mt-6 space-y-3">
      <h3 className="text-lg font-semibold">Pay with UPI app button</h3>
      <p>Customers can always copy your UPI ID. This button also opens their UPI app, but some UPI apps block it for some accounts. Test it before you turn it on.</p>
      <p>On a phone, pay ₹1 from a different bank account.</p>
      {merchant.upi_id && <a className="secondary min-h-11" href={testLink}>Test with ₹1</a>}
      {merchant.upi_button_enabled ? <div className="flex flex-wrap items-center gap-3">
        <p>The button is on.</p>
        <button className="secondary min-h-11" disabled={busy} onClick={() => void toggleButton(false)}>Turn off</button>
      </div> : <div className="grid justify-items-start gap-3">
        <label className="control-label flex items-start gap-2"><input type="checkbox" disabled={!merchant.upi_id}
          checked={!!merchant.upi_id && receivedForId === merchant.upi_id}
          onChange={event => setReceivedForId(event.target.checked ? merchant.upi_id ?? '' : '')} />The ₹1 reached my account</label>
        <button className="primary min-h-11" disabled={busy || !merchant.upi_id || receivedForId !== merchant.upi_id}
          onClick={() => void toggleButton(true)}>Turn on the button</button>
      </div>}
    </div>{message && <p role="status" className="mt-3 text-sm">{message}</p>}
  </section>
}
