import { useState } from 'react'
import { api, errorMessage } from '../lib/api'
import type { OwnerBooking, OwnerBookingPage } from '../lib/types'
import { useDashboardQuery } from '../lib/useDashboardQuery'

const pageSize = 50
const statusLabels: Record<string, string> = {
  COMPLETED: 'Attended', NO_SHOW: 'No-show', PAYMENT_UNDER_REVIEW: 'Payment under review',
  PENDING_PAYMENT: 'Pending payment', CONFIRMED: 'Confirmed', CANCELLED: 'Cancelled', EXPIRED: 'Expired',
}

export function ClassRoster({ scheduleId, capacity }: { scheduleId: string; capacity: number }) {
  const [date, setDate] = useState('')
  const [offset, setOffset] = useState(0)
  const [pending, setPending] = useState<string>()
  const [error, setError] = useState('')
  const query = useDashboardQuery<OwnerBookingPage>('/merchants/me/bookings', {
    period: 'all', class_schedule_id: scheduleId, class_date: date, limit: pageSize, offset,
  }, Boolean(date))
  const items = query.data?.items ?? []
  async function mark(booking: OwnerBooking, attended: boolean) {
    const correction = booking.booking_status === 'COMPLETED' || booking.booking_status === 'NO_SHOW'
    if (correction && !window.confirm('Correct this attendance record?')) return
    setPending(booking.id)
    setError('')
    try {
      await api.post(`/merchants/me/bookings/${booking.id}/attendance`, { attended, confirm_correction: correction })
      query.reload()
    } catch (requestError) {
      setError(errorMessage(requestError))
    } finally {
      setPending(undefined)
    }
  }
  return <details className="mt-2">
    <summary>Attendance roster</summary>
    <label className="mt-2 block">Class date<input type="date" value={date} onChange={event => { setDate(event.target.value); setOffset(0); setError('') }} /></label>
    {query.data && date && <p className="my-2 text-sm">{query.data.total} records · default capacity {capacity}</p>}
    {date && (error || query.error) && <p role="alert">{error || query.error}</p>}
    {date && query.data && !items.length && <p>No bookings for this class date.</p>}
    {!!date && <ul className="divide-y">
      {items.map(booking => {
        const canMark = booking.booking_status === 'CONFIRMED' || Boolean(booking.can_correct)
        return <li key={booking.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
          <div><span>{booking.customer_name}</span>{booking.is_demo && <span> · Trial</span>}<p className="text-xs">{statusLabels[booking.booking_status] ?? 'Upcoming'}</p></div>
          {canMark && <div className="flex flex-wrap gap-2">
            <button type="button" className="secondary" disabled={Boolean(pending) || booking.booking_status === 'COMPLETED'} onClick={() => void mark(booking, true)}>Attended</button>
            <button type="button" className="secondary" disabled={Boolean(pending) || booking.booking_status === 'NO_SHOW'} onClick={() => void mark(booking, false)}>No-show</button>
          </div>}
        </li>
      })}
    </ul>}
    {offset > 0 && <button type="button" onClick={() => setOffset(offset - pageSize)}>Previous</button>}
    {query.data && offset + pageSize < query.data.total && <button type="button" onClick={() => setOffset(offset + pageSize)}>Next</button>}
  </details>
}
