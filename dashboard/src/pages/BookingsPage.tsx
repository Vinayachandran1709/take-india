import { useState, type FormEvent } from 'react'

import { BookingCard } from '../components/BookingCard'
import { useBookingCardActions } from '../lib/useBookingCardActions'
import { ManualBooking } from '../components/ManualBooking'
import type { OwnerBookingPage } from '../lib/types'
import { useDashboardQuery } from '../lib/useDashboardQuery'

const statuses = ['CONFIRMED', 'COMPLETED', 'NO_SHOW', 'CANCELLED', 'PENDING_PAYMENT', 'PAYMENT_UNDER_REVIEW', 'EXPIRED']

export function BookingsPage() {
  const review = new URLSearchParams(window.location.search).has('review')
  const [period, setPeriod] = useState(review ? 'all' : 'today')
  const [status, setStatus] = useState(review ? 'PAYMENT_UNDER_REVIEW' : '')
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [needsVerification, setNeedsVerification] = useState(false)
  const [refundOnly, setRefundOnly] = useState(false)
  const [offset, setOffset] = useState(0)
  const { data: page, loading, error: queryError, reload } = useDashboardQuery<OwnerBookingPage>('/merchants/me/bookings',
    { period, booking_status: status || undefined, search: query, offset, limit: 25,
      needs_verification: needsVerification, refund_due: refundOnly })
  const actions = useBookingCardActions(reload)
  const error = actions.error || queryError

  function find(event: FormEvent) {
    event.preventDefault()
    setOffset(0)
    setQuery(search.trim())
  }

  return <div className="mx-auto max-w-6xl">
    <h1 className="text-3xl font-bold">Bookings</h1>
    <p className="mt-2 text-[#68756e]">Find bookings and record attendance. Times use {page?.timezone ?? 'your business timezone'}.</p>
    <ManualBooking onDone={reload} />
    <form onSubmit={find} className="panel mt-6 grid items-end gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <label>Dates<select value={period} onChange={(event) => { setPeriod(event.target.value); setOffset(0) }}>
        <option value="today">Today</option><option value="upcoming">Upcoming</option>
        <option value="past">Past</option><option value="all">All dates</option>
      </select></label>
      <label>Status<select value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0) }}>
        <option value="">All statuses</option>{statuses.map((value) => <option key={value} value={value}>{value.replaceAll('_', ' ').toLowerCase()}</option>)}
      </select></label>
      <label>Customer, phone, service or reference<input value={search} maxLength={120} onChange={(event) => setSearch(event.target.value)} /></label>
      <button type="submit" className="primary">Search bookings</button>
      <label className="flex items-center gap-2"><input type="checkbox" checked={needsVerification} onChange={(event) => { setNeedsVerification(event.target.checked); setOffset(0) }} />Needs verification</label>
      <label className="flex items-center gap-2"><input type="checkbox" checked={refundOnly} onChange={(event) => { setRefundOnly(event.target.checked); setOffset(0) }} />Refund review due</label>
    </form>
    {error && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-4 text-red-700">{error}</p>}
    {loading && <div role="status" aria-label="Loading bookings" className="panel mt-6 h-48 animate-pulse" />}
    {!loading && !error && page?.items.length === 0 && <p className="panel mt-6">No bookings match these filters.</p>}
    {page && <>
      <ol className="mt-6 space-y-4">{page.items.map((booking) => <li key={booking.id}>
        <BookingCard booking={booking} slug={page.merchant_slug} actions={actions} />
      </li>)}</ol>
      <nav className="mt-6 flex items-center justify-between gap-3" aria-label="Booking pages">
        <button className="secondary" disabled={offset === 0 || loading} onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</button>
        <p>{page.total === 0 ? '0' : `${offset + 1}–${Math.min(offset + 25, page.total)}`} of {page.total}</p>
        <button className="secondary" disabled={offset + 25 >= page.total || loading} onClick={() => setOffset(offset + 25)}>Next</button>
      </nav>
    </>}
  </div>
}
