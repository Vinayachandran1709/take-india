import { useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import { invalidateDashboardQueries } from '../lib/dashboard-cache'
import { rupees } from '../lib/money'
import { useQuickAdd } from '../lib/quick-add'
import { displayDate } from '../lib/time'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import type { OwnerBooking } from '../lib/types'
import { Sheet } from './Sheet'

const methodKey = 'typein.recent-payment-method'
const methods = ['UPI', 'Cash', 'Card', 'Other']
const weeks = [2, 3, 4, 6, 8]

function dateAfter(day: string, after: number) {
  const date = new Date(day + 'T00:00:00Z')
  date.setUTCDate(date.getUTCDate() + after)
  return date.toISOString().slice(0, 10)
}

function FinishForm({ booking, attended, onClose, onDone }: {
  booking: OwnerBooking; attended: boolean; onClose: () => void; onDone: () => void
}) {
  const openAdd = useQuickAdd()
  const [choice, setChoice] = useState(Number(booking.total_amount) > Number(booking.amount_paid) ? 'all' : 'none')
  const [method, setMethod] = useState(() => {
    try { const stored = localStorage.getItem(methodKey); return methods.find(item => item === stored) ?? 'UPI' }
    catch { return 'UPI' }
  })
  const [change, setChange] = useState(false)
  const [total, setTotal] = useState(booking.total_amount)
  const [next, setNext] = useState(booking.repeat_after_days ? String(booking.repeat_after_days) : '')
  const [picked, setPicked] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [missed, setMissed] = useState(false)
  const money = attended && !booking.client_plan_id
  const left = Math.max(0, Number(total) - Number(booking.amount_paid))
  const due = next === 'pick' ? picked : next ? dateAfter(booking.booking_date, Number(next)) : ''
  const sessions = booking.plan_sessions_left
  const planText = sessions != null && (attended || booking.plan_no_show_counts)
    ? '1 session will be used. ' + Math.max(sessions - 1, 0) + ' left after this.' : ''

  function startAnother(day?: string) {
    if (!booking.customer_id) return
    openAdd?.({ client: { id: booking.customer_id, name: booking.client_name ?? booking.customer_name,
      lastFour: booking.customer_phone.slice(-4), messagesOkay: Boolean(booking.can_message) },
      person: booking.person_id && booking.person_name ? { id: booking.person_id, name: booking.person_name } : undefined,
      serviceId: booking.service_id, staffId: booking.staff_member_id, day })
    onClose()
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const values = new FormData(event.currentTarget)
    const received = money && choice === 'all' ? left.toFixed(2) : money && choice === 'some' ? values.get('received') : '0'
    setBusy(true); setError('')
    try {
      await api.post('/merchants/me/bookings/' + booking.id + '/finish', {
        attended, received, method: money && Number(received) > 0 ? method.toUpperCase() : null,
        total: money && change ? total : null, next_visit_on: attended && due ? due : null,
        offers_consent: attended && values.has('consent'),
      })
      if (Number(received) > 0) { try { localStorage.setItem(methodKey, method) } catch { /* Optional preference. */ } }
      invalidateDashboardQueries(); onDone()
      if (values.has('book_now')) startAnother(due || undefined)
      else if (attended) onClose()
      else setMissed(true)
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }

  if (missed) return <><p role="status" className="my-4">Attendance saved.</p>
    <button className="primary" onClick={() => startAnother()} disabled={!booking.customer_id}>Book again</button></>
  return <form onSubmit={event => void save(event)} className="grid gap-4 py-3">
    {!attended && <p>{booking.person_name ?? booking.customer_name} didn't come?</p>}
    {planText && <p>{planText}</p>}
    {money && <fieldset className="grid gap-2"><legend className="font-semibold">Left to pay {rupees(left)}</legend>
      {left > 0 && <div className="flex flex-wrap gap-2">{[['all', 'Received ' + rupees(left)],
        ['some', 'Another amount'], ['none', 'Not paid yet']].map(([value, label]) =>
          <button className={choice === value ? 'primary' : 'secondary'} type="button" key={value}
            aria-pressed={choice === value} onClick={() => setChoice(value)}>{label}</button>)}</div>}
      {choice === 'some' && left > 0 && <label>Amount received<input type="number" name="received" required min="0.01"
        max={left.toFixed(2)} step="0.01"/></label>}
      {choice !== 'none' && left > 0 && <label>Method<select aria-label="Method" value={method} onChange={event => setMethod(event.target.value)}>
        {methods.map(value => <option key={value}>{value}</option>)}</select></label>}
      <label><input type="checkbox" checked={change} onChange={event => { setChange(event.target.checked); setTotal(booking.total_amount) }}/> Change final amount</label>
      {change && <label>Final amount<input type="number" required step="0.01" value={total}
        min={Math.max(Number(booking.amount_paid), Number(booking.amount_to_pay))} onChange={event => setTotal(event.target.value)}/></label>}</fieldset>}
    {attended && <fieldset className="grid gap-2"><legend className="font-semibold">Next visit</legend>
      <div className="flex flex-wrap gap-2">{[['', 'None'], ...weeks.map(value => [String(value * 7), value + ' weeks']), ['pick', 'Pick a date']]
        .map(([value, label]) => <button className={value === next ? 'primary' : 'secondary'} type="button" key={value}
          aria-pressed={next === value} onClick={() => setNext(value)}>{label}</button>)}</div>
      {next === 'pick' && <label>Next visit date<input type="date" required value={picked} onChange={event => setPicked(event.target.value)}/></label>}
      {due && <p>{displayDate(due)}</p>}
      {due && booking.customer_id && <label><input type="checkbox" name="book_now"/> Book the time now</label>}
      {due && !booking.offers_consent && <label><input type="checkbox" name="consent"/> The customer agreed to get a reminder on WhatsApp</label>}</fieldset>}
    {error && <p role="alert" className="text-red-700">{error}</p>}
    <button className="primary" disabled={busy}>{busy ? 'Saving…' : attended ? 'Save' : 'Yes, save'}</button>
  </form>
}

export function FinishVisitSheet({ booking, attended, onClose, onDone }: {
  booking: OwnerBooking; attended: boolean; onClose: () => void; onDone: () => void
}) {
  const detail = useDashboardQuery<OwnerBooking>('/merchants/me/bookings/' + booking.id)
  return <Sheet title={attended ? 'Finish visit' : "Didn't come"} onClose={onClose}>
    {detail.error ? <p role="alert">{detail.error}</p> : detail.data
      ? <FinishForm booking={detail.data} attended={attended} onClose={onClose} onDone={onDone}/>
      : <p role="status">Loading visit…</p>}
  </Sheet>
}
