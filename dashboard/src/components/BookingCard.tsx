import { useState } from 'react'
import { MessageSheet } from './MessageSheet'
import { rupees } from '../lib/money'
import { displayTime, whenText } from '../lib/time'
import type { MessageKind, OwnerBooking } from '../lib/types'
import type { useBookingCardActions } from '../lib/useBookingCardActions'
import { OwnerReschedule } from './OwnerReschedule'
import { PrivateLink } from './PrivateLink'

export function BookingCard({ booking, actions }: {
  booking: OwnerBooking
  actions: ReturnType<typeof useBookingCardActions>
}) {
  const { editing, setEditing, choosingCancel, setChoosingCancel, busy,
    stopUpdates, cancel, attendance, paymentAction, reload } = actions
  const [messageKind, setMessageKind] = useState<MessageKind>()
  return <article className="panel">
  <div className="flex flex-wrap justify-between gap-3">
    <div><h2>{booking.service_title}</h2><p className="mt-1">{whenText(booking.booking_date, booking.start_time)}–{displayTime(booking.end_time)}</p></div>
    <span className="tag self-start">{booking.booking_status.replaceAll('_', ' ').toLowerCase()}</span>
    {booking.is_demo && <span className="tag self-start">Demo</span>}
  </div>
  <p className="mt-3">{booking.customer_name} · <a className="underline" href={`tel:${booking.customer_phone}`}>{booking.customer_phone}</a></p>
  {Boolean(booking.appointment_items?.length) && <ul className="my-2 text-sm">
    {booking.appointment_items?.map((item, index) => <li key={index}>{item.label} · {rupees(item.price)} · {item.minutes} min</li>)}
  </ul>}
  <p className="mt-1 text-sm text-[#68756e]">{booking.booking_reference} · Service {rupees(booking.total_amount)} · Recorded received {rupees(booking.amount_paid)}</p>
  <p className="mt-2 text-sm">Advance: {booking.advance_status.replaceAll('_', ' ').toLowerCase()}{booking.advance_status === 'CLAIMED' ? ' (receipt unverified)' : ''} · Requested {rupees(booking.amount_to_pay)}</p>
  {booking.can_correct && <button className="secondary mt-3" disabled={!!busy} onClick={() => void attendance(booking, booking.booking_status === 'NO_SHOW')}>Correct to {booking.booking_status === 'NO_SHOW' ? 'attended' : 'no-show'} (within 24 hours)</button>}
  {booking.customer_note && <p className="break-words">Customer note · {booking.customer_note}</p>}
  {booking.staff_name && <p>Staff · {booking.staff_name}</p>}
  {booking.can_message && <button className="secondary mt-3" disabled={!!busy} onClick={() => void stopUpdates(booking)}>Stop WhatsApp updates</button>}
  {booking.advance_status === 'CLAIMED' && <strong className="mt-2 block rounded bg-amber-100 p-3 text-amber-950">Unverified UPI · Check your bank before confirming</strong>}
  {!!Object.keys(booking.intake_responses ?? {}).length && <details className="mt-2"><summary>Intake answers</summary>{Object.entries(booking.intake_responses ?? {}).map(([key,value]) => <p className="break-words" key={key}>{key} · {String(value)}</p>)}</details>}
  {['CONFIRMED','PENDING_PAYMENT','PAYMENT_UNDER_REVIEW'].includes(booking.booking_status) && <PrivateLink id={booking.id} />}
  {booking.can_retain && <button className="secondary mt-3" disabled={!!busy} onClick={() => void paymentAction(booking, 'retained')}>Keep the money (customer accepted this rule)</button>}
  {booking.refund_resolution === 'retained' && <p>Advance retained per policy</p>}
  {booking.advance_status === 'RECEIVED' && ['CONFIRMED','COMPLETED'].includes(booking.booking_status) && Number(booking.total_amount) > Number(booking.amount_paid) && <button className="secondary mt-3" disabled={!!busy} onClick={() => void paymentAction(booking, 'balance')}>Balance {rupees(Number(booking.total_amount) - Number(booking.amount_paid))} received offline</button>}
  {booking.reference_used_before && <p className="mt-3 rounded-xl bg-amber-100 p-3 text-amber-950">This UPI reference was also used on another booking. Check carefully.</p>}
  {booking.payment_txn_ref && <p className="mt-1 break-words text-sm">Customer-supplied reference (unverified): {booking.payment_txn_ref}</p>}
  {((['CLAIMED', 'PAY_AT_VENUE'].includes(booking.advance_status) && ['CONFIRMED','PAYMENT_UNDER_REVIEW'].includes(booking.booking_status)) || (booking.advance_status === 'AWAITING' && ['PENDING_PAYMENT', 'PAYMENT_UNDER_REVIEW', 'EXPIRED', 'CANCELLED'].includes(booking.booking_status)) || (booking.advance_status === 'CLAIMED' && booking.refund_due)) && <button className="secondary mt-3" disabled={busy !== ''} onClick={() => void paymentAction(booking, 'received')}>Mark {rupees(booking.advance_status === 'PAY_AT_VENUE' ? booking.total_amount : booking.amount_to_pay)} received offline{['EXPIRED', 'CANCELLED'].includes(booking.booking_status) ? ' · keep closed, refund due' : ''}</button>}
  {['AWAITING', 'CLAIMED'].includes(booking.advance_status) && ['CONFIRMED', 'PENDING_PAYMENT', 'PAYMENT_UNDER_REVIEW', 'EXPIRED'].includes(booking.booking_status) && <button className="secondary mt-3" disabled={busy !== ''} onClick={() => void paymentAction(booking, 'not-received')}>Not received - cancel</button>}
  {booking.payment_review_required && <p className="mt-2 text-sm font-semibold">Payment needs owner verification.</p>}
  {booking.refund_due && <p className="mt-2 text-sm font-semibold">{booking.advance_status === 'CLAIMED' ? 'Refund review: advance claimed, receipt unverified.' : 'Refund due: resolve directly with the customer offline.'}</p>}
  {booking.refund_due && <div className="mt-3 flex flex-wrap gap-2"><button className="secondary" disabled={busy !== ''} onClick={() => void paymentAction(booking, 'refunded')}>Mark refunded offline</button>{booking.advance_status === 'CLAIMED' && <button className="secondary" disabled={busy !== ''} onClick={() => void paymentAction(booking, 'not_received')}>Verified not received</button>}</div>}
  {booking.booking_status === 'CONFIRMED' && <div className="mt-4 flex flex-wrap gap-2">
    <button className="secondary" disabled={busy !== ''} onClick={() => setEditing(editing === booking.id ? '' : booking.id)}>Reschedule</button>
    <button className="secondary" disabled={busy !== ''} onClick={() => void attendance(booking, true)}>{busy === booking.id ? 'Saving…' : 'Mark attended'}</button>
    <button className="secondary" disabled={busy !== ''} onClick={() => void attendance(booking, false)}>Mark no-show</button>
  </div>}
  {['CONFIRMED', 'PENDING_PAYMENT', 'PAYMENT_UNDER_REVIEW'].includes(booking.booking_status) && (
    choosingCancel === booking.id ? <div className="mt-3">
      <p>Who is cancelling?</p>
      <div className="mt-2 flex flex-wrap gap-2">
        <button className="secondary min-h-11" disabled={!!busy} onClick={() => void cancel(booking, 'CUSTOMER_REQUEST')}>The customer asked to cancel</button>
        <button className="secondary min-h-11" disabled={!!busy} onClick={() => void cancel(booking, 'BUSINESS')}>We need to cancel</button>
        <button className="secondary min-h-11" disabled={!!busy} onClick={() => setChoosingCancel('')}>Keep booking</button>
      </div>
    </div> : <button className="secondary mt-3 min-h-11" disabled={!!busy} onClick={() => setChoosingCancel(booking.id)}>Cancel booking</button>
  )}
  {editing === booking.id && booking.booking_status === 'CONFIRMED' && <OwnerReschedule booking={booking} onClose={() => setEditing('')} onDone={() => { setEditing(''); reload() }} />}
    {booking.can_message && <div className="mt-4 flex flex-wrap gap-2">
      {!booking.pending_message_kind && booking.last_message_kind && <button className="secondary min-h-11" onClick={() => setMessageKind(booking.last_message_kind ?? undefined)}>Send message again</button>}
      {booking.pending_message_kind && <button className="secondary min-h-11" onClick={() => setMessageKind(booking.pending_message_kind ?? undefined)}>Send message</button>}
      {booking.can_send_reminder && <button className="secondary min-h-11" onClick={() => setMessageKind('REMINDER')}>Send reminder</button>}
      {booking.can_send_payment_link && <button className="secondary min-h-11" onClick={() => setMessageKind('PAYMENT_LINK')}>Send payment link</button>}
    </div>}
    {messageKind && <MessageSheet id={booking.id} kind={messageKind} name={booking.customer_name}
      onClose={() => setMessageKind(undefined)} onTaskChanged={reload} />}
  </article>
}
