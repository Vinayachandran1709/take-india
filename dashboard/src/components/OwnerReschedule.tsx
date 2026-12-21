import { displayTime } from '../lib/time'
import { useEffect, useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import type { OwnerBooking } from '../lib/types'

type Slot = { start_time: string; available: boolean; batch_schedule_id?: string; teacher_name?: string;
  available_staff?: { id: string; name: string }[] }
const slotKey = (slot: Slot) => `${slot.start_time}|${slot.batch_schedule_id ?? ''}`

export function OwnerReschedule({ booking, slug, onDone, onClose }: {
  booking: OwnerBooking; slug: string; onDone: () => void; onClose: () => void
}) {
  const [date, setDate] = useState(booking.booking_date)
  const [start, setStart] = useState('')
  const [agreed, setAgreed] = useState(false)
  const [slots, setSlots] = useState<{ date: string; items: Slot[]; error: string }>({ date: '', items: [], error: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const loading = slots.date !== date

  useEffect(() => {
    const controller = new AbortController()
    api.get<{ available_slots: Slot[] }>(`/storefront/${encodeURIComponent(slug)}/available-slots`, {
      signal: controller.signal, params: { service_id: booking.service_id, date },
    }).then(({ data }) => {
      if (!controller.signal.aborted) setSlots({ date, items: data.available_slots.filter((slot) =>
        slot.available && (slot.batch_schedule_id || booking.staff_requested === false || !booking.staff_member_id || slot.available_staff?.some((staff) => staff.id === booking.staff_member_id))), error: '' })
    }).catch((requestError) => {
      if (!controller.signal.aborted) setSlots({ date, items: [], error: errorMessage(requestError) })
    })
    return () => controller.abort()
  }, [date, booking.service_id, booking.staff_member_id, booking.staff_requested, slug])

  async function save(event: FormEvent) {
    event.preventDefault()
    if (busy || !agreed || !start || loading) return
    const chosen = slots.items.find((slot) => slotKey(slot) === start)
    if (!chosen) return
    setBusy(true)
    setError('')
    try {
      await api.post(`/merchants/me/bookings/${booking.id}/reschedule`, {
        new_booking_date: date, new_start_time: chosen.start_time, customer_agreed: agreed,
        new_batch_schedule_id: chosen.batch_schedule_id ?? null,
      })
      onDone()
    } catch (requestError) { setError(errorMessage(requestError)) }
    finally { setBusy(false) }
  }

  return <form onSubmit={save} className="mt-4 grid gap-4 rounded-xl bg-[#f4f7f5] p-4" aria-label="Reschedule booking">
    <p className="text-sm">Agree the new time with your customer first. Availability is checked again when you save.</p>
    <label>New date<input type="date" required value={date} onChange={(event) => { setDate(event.target.value); setStart('') }} /></label>
    <label>Available time<select required disabled={loading || busy} value={start} onChange={(event) => setStart(event.target.value)}>
      <option value="">{loading ? 'Loading availability…' : 'Choose a time'}</option>
      {!loading && slots.items.map((slot) => <option key={slotKey(slot)} value={slotKey(slot)}>{displayTime(slot.start_time)}{slot.teacher_name ? ` · ${slot.teacher_name}` : ''}</option>)}
    </select></label>
    {!loading && !slots.error && slots.items.length === 0 && <p role="status">No available times on this date. Choose another day.</p>}
    <label className="flex items-center gap-2"><input type="checkbox" required checked={agreed} onChange={(event) => setAgreed(event.target.checked)} />The customer agreed to this new time.</label>
    {(error || slots.error) && <p role="alert" className="text-red-700">{error || slots.error}</p>}
    <div className="flex gap-2"><button className="primary" disabled={busy || !start || !agreed || loading}>{busy ? 'Saving…' : 'Confirm reschedule'}</button><button type="button" className="secondary" disabled={busy} onClick={onClose}>Keep current booking</button></div>
  </form>
}
