import { useState, type FormEvent } from 'react'
import { api, errorMessage } from '../lib/api'
import type { Merchant } from '../lib/types'

const intervals = [15, 30, 60]
const gaps = [0, 5, 10, 15, 20, 30, 45, 60]
const windows = [14, 30, 60, 90, 180, 365]
const notices = [[0, 'No limit'], [60, '1 hour'], [120, '2 hours'], [240, '4 hours'],
  [720, '12 hours'], [1440, '1 day'], [2880, '2 days']] as const

export function BookingRules({ merchant, onSaved }: {
  merchant: Merchant; onSaved: (merchant: Merchant) => void
}) {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const values = Object.fromEntries(Array.from(form, ([name, value]) => [
      name, name === 'station_limit' && value === '' ? null : Number(value),
    ]))
    setBusy(true); setMessage('')
    try {
      const { data } = await api.patch<Merchant>('/merchant/me', values)
      onSaved(data); setMessage('Booking times saved.')
    } catch (failure) { setMessage(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  return <section className="panel mt-7"><h2>Booking times</h2>
    <form onSubmit={save} className="mt-4 grid gap-4 sm:grid-cols-2">
      <label>Show start times every<select name="slot_interval_minutes" defaultValue={merchant.slot_interval_minutes ?? 30}>
        {intervals.map(value => <option key={value} value={value}>{value} minutes</option>)}
      </select></label>
      <label>Customers must book at least<select name="min_notice_minutes" defaultValue={merchant.min_notice_minutes ?? 60}>
        {notices.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>
      <label>Gap after each appointment<select name="buffer_minutes" defaultValue={merchant.buffer_minutes ?? 0}>
        {gaps.map(value => <option key={value} value={value}>{value ? value + ' minutes' : 'None'}</option>)}
      </select></label>
      <div>
        <label>Customers can book up to<select name="booking_window_days" defaultValue={merchant.booking_window_days ?? 90}>
          {windows.map(value => <option key={value} value={value}>{value}</option>)}
        </select></label>
        <p className="mt-1 text-sm">days ahead</p>
      </div>
      <label>How many appointments can happen at the same time?<input name="station_limit" type="number"
        min={1} max={50} defaultValue={merchant.station_limit ?? ''} placeholder="No limit"/></label>
      <label>Online bookings per phone in 24 hours<select name="public_booking_limit"
        defaultValue={merchant.public_booking_limit ?? 5}>
        {[3, 5, 10].map(value => <option key={value} value={value}>{value}</option>)}
      </select></label>
      <p className="text-sm sm:col-span-2">When you add a booking yourself, only the gap applies. Class times come from your class timetable.</p>
      <button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save booking times'}</button>
    </form>
    {message && <p role="status" className="mt-3 text-sm">{message}</p>}
  </section>
}
