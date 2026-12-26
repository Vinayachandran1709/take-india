import { Link, useParams } from 'react-router-dom'

import { BookingCard } from '../components/BookingCard'
import { useBookingCardActions } from '../lib/useBookingCardActions'
import { useSession } from '../lib/session'
import type { OwnerBooking } from '../lib/types'
import { useDashboardQuery } from '../lib/useDashboardQuery'

export function BookingPage() {
  const { bookingId } = useParams()
  const { merchant } = useSession()
  const { data, loading, error, errorStatus, reload } = useDashboardQuery<OwnerBooking>(
    '/merchants/me/bookings/' + encodeURIComponent(bookingId ?? ''), undefined, Boolean(bookingId),
  )
  const actions = useBookingCardActions(reload)
  const problem = errorStatus === 404 ? 'This booking was not found in this account.' : actions.error || error
  return <div className="mx-auto max-w-6xl">
    <Link className="inline-flex min-h-11 items-center underline" to="/dashboard/bookings">← All bookings</Link>
    <h1 className="mt-4 text-3xl font-bold">Booking</h1>
    {problem && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-4 text-red-700">{problem}</p>}
    {loading && <div role="status" aria-label="Loading booking" className="panel mt-6 h-48 animate-pulse" />}
    {!error && data && merchant && <div className="mt-6"><BookingCard key={data.id} booking={data} slug={merchant.slug} actions={actions} /></div>}
  </div>
}
