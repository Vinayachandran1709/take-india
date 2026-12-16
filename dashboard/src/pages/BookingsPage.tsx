import { useEffect, useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import { OwnerReschedule } from '../components/OwnerReschedule'
import { ManualBooking } from '../components/ManualBooking'
import type { OwnerBooking, OwnerBookingPage } from '../lib/types'

const statuses = ['CONFIRMED', 'COMPLETED', 'NO_SHOW', 'CANCELLED', 'PENDING_PAYMENT', 'EXPIRED']

export function BookingsPage() {
  const [period, setPeriod] = useState('today')
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [needsVerification, setNeedsVerification] = useState(false)
  const [refundOnly, setRefundOnly] = useState(false)
  const [editing, setEditing] = useState('')
  const [offset, setOffset] = useState(0)
  const [result, setResult] = useState<{ key: string; page: OwnerBookingPage | null; error: string }>({ key: '', page: null, error: '' })
  const [actionError, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [revision, setRevision] = useState(0)
  const requestKey = JSON.stringify([period, status, query, offset, needsVerification, refundOnly, revision])
  const loading = result.key !== requestKey
  const page = loading ? null : result.page
  const error = actionError || (loading ? '' : result.error)

  useEffect(() => {
    const controller = new AbortController()
    api.get<OwnerBookingPage>('/merchants/me/bookings', {
      signal: controller.signal,
      params: { period, booking_status: status || undefined, search: query, offset,
        limit: 25, needs_verification: needsVerification, refund_due: refundOnly },
    }).then(({ data }) => { if (!controller.signal.aborted) setResult({ key: requestKey, page: data, error: '' }) })
      .catch((requestError) => { if (!controller.signal.aborted) setResult({ key: requestKey, page: null, error: errorMessage(requestError) }) })
    return () => controller.abort()
  }, [period, status, query, offset, needsVerification, refundOnly, revision, requestKey])

  async function cancel(booking: OwnerBooking) {
    if (!window.confirm(`Cancel ${booking.booking_reference}? Any claimed/received advance will be flagged for offline refund review.`)) return
    setBusy(booking.id)
    setError('')
    try {
      await api.post(`/merchants/me/bookings/${booking.id}/cancel`)
      setRevision((value) => value + 1)
    } catch (requestError) { setError(errorMessage(requestError)) }
    finally { setBusy('') }
  }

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

  async function paymentAction(booking: OwnerBooking, action: 'received' | 'not-received' | 'refunded' | 'not_received') {
    const messages = { received: 'I verified that this advance was received.', 'not-received': 'I did not receive this money. Cancel the booking without a refund obligation.', refunded: 'I have completed the refund directly with the customer, offline.', not_received: 'I checked this claim and did not receive the money. Clear the refund review.' }
    if (!window.confirm(`${booking.booking_reference}: ${messages[action]}`)) return
    setBusy(booking.id); setError('')
    try {
      if (action === 'received' || action === 'not-received') await api.post(`/merchants/me/bookings/${booking.id}/payment/${action}`, action === 'received' ? { received: true } : {})
      else await api.post(`/merchants/me/bookings/${booking.id}/refund-resolution`, { outcome: action, owner_attested: true })
      setRevision((value) => value + 1)
    } catch (error) { setError(errorMessage(error)) }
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
    <ManualBooking onDone={() => setRevision((value) => value + 1)} />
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
      <label className="flex items-center gap-2"><input type="checkbox" checked={refundOnly} onChange={(event) => { setRefundOnly(event.target.checked); setOffset(0) }} />Refund review due</label>
    </form>
    {error && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-4 text-red-700">{error}</p>}
    {loading && <p role="status" className="mt-6">Loading bookings…</p>}
    {!loading && !error && page?.items.length === 0 && <p className="panel mt-6">No bookings match these filters.</p>}
    {!loading && !error && page && <>
      <ol className="mt-6 space-y-4">{page.items.map((booking) => <li key={booking.id} className="panel">
        <div className="flex flex-wrap justify-between gap-3">
          <div><h2>{booking.service_title}</h2><p className="mt-1">{booking.booking_date} · {booking.start_time.slice(0, 5)}–{booking.end_time.slice(0, 5)}</p></div>
          <span className="tag self-start">{booking.booking_status.replaceAll('_', ' ')}</span>
          {booking.is_demo && <span className="tag self-start">Demo</span>}
        </div>
        <p className="mt-3">{booking.customer_name} · <a className="underline" href={`tel:${booking.customer_phone}`}>{booking.customer_phone}</a></p>
        <p className="mt-1 text-sm text-[#68756e]">{booking.booking_reference} · Service ₹{booking.total_amount} · Recorded received ₹{booking.amount_paid}</p>
        <p className="mt-2 text-sm">Advance: {booking.advance_status.replaceAll('_', ' ')}{booking.advance_status === 'CLAIMED' ? ' (receipt unverified)' : ''} · Requested ₹{booking.amount_to_pay}</p>
        {booking.payment_txn_ref && <p className="mt-1 break-words text-sm">Customer-supplied reference (unverified): {booking.payment_txn_ref}</p>}
        {((['CLAIMED', 'PAY_AT_VENUE'].includes(booking.advance_status) && booking.booking_status === 'CONFIRMED') || (booking.advance_status === 'AWAITING' && ['PENDING_PAYMENT', 'EXPIRED', 'CANCELLED'].includes(booking.booking_status)) || (booking.advance_status === 'CLAIMED' && booking.refund_due)) && <button className="secondary mt-3" disabled={busy !== ''} onClick={() => void paymentAction(booking, 'received')}>Mark ₹{booking.advance_status === 'PAY_AT_VENUE' ? booking.total_amount : booking.amount_to_pay} received offline{['EXPIRED', 'CANCELLED'].includes(booking.booking_status) ? ' · keep closed, refund due' : ''}</button>}
        {['AWAITING', 'CLAIMED'].includes(booking.advance_status) && ['CONFIRMED', 'PENDING_PAYMENT', 'EXPIRED'].includes(booking.booking_status) && <button className="secondary mt-3" disabled={busy !== ''} onClick={() => void paymentAction(booking, 'not-received')}>Not received · cancel</button>}
        {booking.payment_review_required && <p className="mt-2 text-sm font-semibold">Payment needs owner verification.</p>}
        {booking.refund_due && <p className="mt-2 text-sm font-semibold">{booking.advance_status === 'CLAIMED' ? 'Refund review: advance claimed, receipt unverified.' : 'Refund due: resolve directly with the customer offline.'}</p>}
        {booking.refund_due && <div className="mt-3 flex flex-wrap gap-2"><button className="secondary" disabled={busy !== ''} onClick={() => void paymentAction(booking, 'refunded')}>Mark refunded offline</button>{booking.advance_status === 'CLAIMED' && <button className="secondary" disabled={busy !== ''} onClick={() => void paymentAction(booking, 'not_received')}>Verified not received</button>}</div>}
        {booking.booking_status === 'CONFIRMED' && <div className="mt-4 flex flex-wrap gap-2">
          <button className="secondary" disabled={busy !== ''} onClick={() => setEditing(editing === booking.id ? '' : booking.id)}>Reschedule</button>
          <button className="secondary" disabled={busy !== ''} onClick={() => void attendance(booking, true)}>{busy === booking.id ? 'Saving…' : 'Mark attended'}</button>
          <button className="secondary" disabled={busy !== ''} onClick={() => void attendance(booking, false)}>Mark no-show</button>
        </div>}
        {['CONFIRMED', 'PENDING_PAYMENT'].includes(booking.booking_status) && <button className="secondary mt-3" disabled={busy !== ''} onClick={() => void cancel(booking)}>Cancel booking</button>}
        {editing === booking.id && booking.booking_status === 'CONFIRMED' && <OwnerReschedule booking={booking} slug={page.merchant_slug} onClose={() => setEditing('')} onDone={() => { setEditing(''); setRevision((value) => value + 1) }} />}
      </li>)}</ol>
      <nav className="mt-6 flex items-center justify-between gap-3" aria-label="Booking pages">
        <button className="secondary" disabled={offset === 0 || loading} onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</button>
        <p>{page.total === 0 ? '0' : `${offset + 1}–${Math.min(offset + 25, page.total)}`} of {page.total}</p>
        <button className="secondary" disabled={offset + 25 >= page.total || loading} onClick={() => setOffset(offset + 25)}>Next</button>
      </nav>
    </>}
  </div>
}
