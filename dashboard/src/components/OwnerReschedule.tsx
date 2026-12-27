import { displayTime } from '../lib/time'
import { TimeInput } from './TimeInput'
import { useEffect, useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import type { OwnerBooking } from '../lib/types'

type Slot = { start_time: string; available: boolean; batch_schedule_id?: string; teacher_name?: string;
  latest_start_time?: string; available_staff?: { id: string; name: string }[] }
const slotKey = (slot: Slot) => `${slot.start_time}|${slot.batch_schedule_id ?? ''}`

export function OwnerReschedule({ booking, onDone, onClose }: {
  booking: OwnerBooking; onDone: () => void; onClose: () => void
}) {
  const [date, setDate] = useState(booking.booking_date)
  const [start, setStart] = useState('')
  const [requestTime, setRequestTime] = useState('')
  const [agreed, setAgreed] = useState(false)
  const [slots, setSlots] = useState<{ date: string; items: Slot[]; error: string; request: boolean }>({
    date: '', items: [], error: '', request: false,
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const loading = slots.date !== date
  const chosen = loading ? undefined : slots.items.find(slot => slotKey(slot) === start)
    ?? (slots.request ? slots.items[0] : undefined)
  const ready = !!chosen && (!slots.request || !!requestTime)

  useEffect(() => {
    const controller = new AbortController()
    api.get<{ booking_mode: string; available_slots: Slot[] }>(`/merchants/me/bookings/${booking.id}/available-slots`, {
      signal: controller.signal, params: { date },
    }).then(({ data }) => {
      if (!controller.signal.aborted) setSlots({ date, items: data.available_slots.filter(slot => slot.available),
        error: '', request: data.booking_mode === 'CUSTOM_ORDER' })
    }).catch((requestError) => {
      if (!controller.signal.aborted) setSlots({ date, items: [], error: errorMessage(requestError), request: false })
    })
    return () => controller.abort()
  }, [date, booking.id])

  async function save(event: FormEvent) {
    event.preventDefault()
    if (busy || !agreed || !chosen || !ready) return
    setBusy(true)
    setError('')
    try {
      await api.post(`/merchants/me/bookings/${booking.id}/reschedule`, {
        new_booking_date: date, new_start_time: slots.request ? requestTime : chosen.start_time, customer_agreed: agreed,
        new_batch_schedule_id: chosen.batch_schedule_id ?? null,
      })
      onDone()
    } catch (requestError) { setError(errorMessage(requestError)) }
    finally { setBusy(false) }
  }

  return <form onSubmit={save} className="mt-4 grid gap-4 rounded-xl bg-[#f4f7f5] p-4" aria-label="Reschedule booking">
    <p className="text-sm">Agree the new time with your customer first. Availability is checked again when you save.</p>
    <label>New date<input type="date" required value={date} onChange={(event) => { setDate(event.target.value); setStart(''); setRequestTime('') }} /></label>
    {loading || !slots.request || slots.items.length > 1 ? <label>{slots.request && !loading ? 'Available time window' : 'Available time'}
      <select aria-label={slots.request && !loading ? 'Available time window' : 'Available time'} required
        disabled={loading || busy} value={chosen ? slotKey(chosen) : start}
        onChange={(event) => { setStart(event.target.value); setRequestTime('') }}>
        {(!slots.request || loading) && <option value="">{loading ? 'Loading availability…' : 'Choose a time'}</option>}
        {!loading && slots.items.map((slot) => <option key={slotKey(slot)} value={slotKey(slot)}>
          {displayTime(slot.start_time)}{slots.request && slot.latest_start_time ? '–' + displayTime(slot.latest_start_time) :
            slot.teacher_name ? ' · ' + slot.teacher_name : slot.available_staff?.length
              ? ' · ' + slot.available_staff.map(member => member.name).join(', ') : ''}
        </option>)}
      </select></label> : null}
    {slots.request && chosen && <label>New start time
      <TimeInput aria-label="New start time" required disabled={busy} min={chosen.start_time}
        max={chosen.latest_start_time} value={requestTime} onChange={event => setRequestTime(event.target.value)} />
    </label>}
    {!loading && !slots.error && slots.items.length === 0 && <p role="status">No available times on this date. Choose another day.</p>}
    <label className="control-label flex items-start gap-2"><input type="checkbox" required checked={agreed} onChange={(event) => setAgreed(event.target.checked)} />The customer agreed to this new time.</label>
    {(error || slots.error) && <p role="alert" className="text-red-700">{error || slots.error}</p>}
    <div className="flex flex-wrap gap-2"><button className="primary" disabled={busy || !ready || !agreed}>{busy ? 'Saving…' : 'Confirm reschedule'}</button><button type="button" className="secondary" disabled={busy} onClick={onClose}>Keep current booking</button></div>
  </form>
}
