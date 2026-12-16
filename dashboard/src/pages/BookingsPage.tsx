import { useEffect, useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import type { OwnerBooking, OwnerBookingPage } from '../lib/types'

const statuses = ['CONFIRMED', 'COMPLETED', 'NO_SHOW', 'CANCELLED', 'PENDING_PAYMENT', 'EXPIRED']

export function BookingsPage() {
  const [period, setPeriod] = useState('today')
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [needsVerification, setNeedsVerification] = useState(false)
  const [offset, setOffset] = useState(0)
  const [result, setResult] = useState<{ key: string; page: OwnerBookingPage | null; error: string }>({ key: '', page: null, error: '' })
  const [actionError, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [revision, setRevision] = useState(0)
  const requestKey = JSON.stringify([period, status, query, offset, needsVerification, revision])
  const loading = result.key !== requestKey
  const page = loading ? null : result.page
  const error = actionError || (loading ? '' : result.error)

  useEffect(() => {
    const controller = new AbortController()
    api.get<OwnerBookingPage>('/merchants/me/bookings', {
      signal: controller.signal,
      params: { period, booking_status: status || undefined, search: query, offset,
        limit: 25, needs_verification: needsVerification },
    }).then(({ data }) => { if (!controller.signal.aborted) setResult({ key: requestKey, page: data, error: '' }) })
      .catch((requestError) => { if (!controller.signal.aborted) setResult({ key: requestKey, page: null, error: errorMessage(requestError) }) })
    return () => controller.abort()
  }, [period, status, query, offset, needsVerification, revision, requestKey])

  async function attendance(booking: OwnerBooking, attended: boolean) {
    if (!window.confirm(`Mark ${booking.booking_reference} as ${attended ? 'attended' : 'no-show'}?`)) return
    setBusy(booking.id)
    setError('')
    try {
      await api.post(`/merchants/me/bookings/${booking.id}/attendance`, { attended })
      setRevision((value) => value + 1)
    } catch (requestError) { setError(errorMessage(requestError)) }
    finally { setBusy('') }
  }

  function find(event: FormEvent) {
    event.preventDefault()
    setOffset(0)
    setQuery(search.trim())
  }

  return <div className="mx-auto max-w-6xl">
    <h1 className="text-3xl font-bold">Bookings</h1>
    <p className="mt-2 text-[#68756e]">Find bookings and record attendance. Times use {page?.timezone ?? 'your business timezone'}.</p>
    <form onSubmit={find} className="panel mt-6 grid items-end gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <label>Dates<select value={period} onChange={(event) => { setPeriod(event.target.value); setOffset(0) }}>
        <option value="today">Today</option><option value="upcoming">Upcoming</option>
        <option value="past">Past</option><option value="all">All dates</option>
      </select></label>
      <label>Status<select value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0) }}>
        <option value="">All statuses</option>{statuses.map((value) => <option key={value}>{value}</option>)}
      </select></label>
      <label>Customer, phone, service or reference<input value={search} maxLength={120} onChange={(event) => setSearch(event.target.value)} /></label>
      <button type="submit" className="primary">Search bookings</button>
      <label className="flex items-center gap-2"><input type="checkbox" checked={needsVerification} onChange={(event) => { setNeedsVerification(event.target.checked); setOffset(0) }} />Needs verification</label>
    </form>
    {error && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-4 text-red-700">{error}</p>}
    {loading && <p role="status" className="mt-6">Loading bookings…</p>}
    {!loading && !error && page?.items.length === 0 && <p className="panel mt-6">No bookings match these filters.</p>}
    {!loading && !error && page && <>
      <ol className="mt-6 space-y-4">{page.items.map((booking) => <li key={booking.id} className="panel">
        <div className="flex flex-wrap justify-between gap-3">
          <div><h2>{booking.service_title}</h2><p className="mt-1">{booking.booking_date} · {booking.start_time.slice(0, 5)}–{booking.end_time.slice(0, 5)}</p></div>
          <span className="tag self-start">{booking.booking_status.replaceAll('_', ' ')}</span>
        </div>
        <p className="mt-3">{booking.customer_name} · <a className="underline" href={`tel:${booking.customer_phone}`}>{booking.customer_phone}</a></p>
        <p className="mt-1 text-sm text-[#68756e]">{booking.booking_reference} · Service ₹{booking.total_amount} · Recorded received ₹{booking.amount_paid}</p>
        {booking.payment_review_required && <p className="mt-2 text-sm font-semibold">Payment needs owner verification.</p>}
        {booking.booking_status === 'CONFIRMED' && <div className="mt-4 flex flex-wrap gap-2">
          <button className="secondary" disabled={busy !== ''} onClick={() => void attendance(booking, true)}>{busy === booking.id ? 'Saving…' : 'Mark attended'}</button>
          <button className="secondary" disabled={busy !== ''} onClick={() => void attendance(booking, false)}>Mark no-show</button>
        </div>}
      </li>)}</ol>
      <nav className="mt-6 flex items-center justify-between gap-3" aria-label="Booking pages">
        <button className="secondary" disabled={offset === 0 || loading} onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</button>
        <p>{page.total === 0 ? '0' : `${offset + 1}–${Math.min(offset + 25, page.total)}`} of {page.total}</p>
        <button className="secondary" disabled={offset + 25 >= page.total || loading} onClick={() => setOffset(offset + 25)}>Next</button>
      </nav>
    </>}
  </div>
}
