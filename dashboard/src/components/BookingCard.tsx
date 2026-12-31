import { Ellipsis, MessageCircle, MoveRight, Phone } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { bookingStatusLabels } from '../lib/booking-labels'
import { useOnline } from '../lib/connection'
import { rupees } from '../lib/money'
import { displayTime, paymentMethod, whenText } from '../lib/time'
import type { MessageKind, OwnerBooking } from '../lib/types'
import type { useBookingCardActions } from '../lib/useBookingCardActions'
import { FinishVisitSheet } from './FinishVisitSheet'
import { MessageSheet } from './MessageSheet'
import { OwnerReschedule } from './OwnerReschedule'
import { PrivateLink } from './PrivateLink'
import { Sheet } from './Sheet'

const autoMessageLabels = { SENDING: 'sending', SENT: 'sent', DELIVERED: 'delivered', READ: 'read',
  UNKNOWN: 'not sure if it arrived', NOT_SENT: 'not sent' }
const openStates = ['CONFIRMED','PENDING_PAYMENT','PAYMENT_UNDER_REVIEW']
const phoneNumber = (phone: string) => phone.replace(/\D/g,'')

export function BookingCard({ booking, actions, compact = false }: {
  booking: OwnerBooking
  actions: ReturnType<typeof useBookingCardActions>
  compact?: boolean
}) {
  const { editing, setEditing, choosingCancel, setChoosingCancel, busy,
    stopUpdates, cancel, attendance, paymentAction, reload } = actions
  const [messageKind, setMessageKind] = useState<MessageKind>()
  const [more, setMore] = useState(false)
  const [finish, setFinish] = useState<boolean>()
  const [changePerson, setChangePerson] = useState(false)
  const online = useOnline()
  const disabled = !!busy || !online
  const requested = rupees(booking.amount_to_pay)
  const total = rupees(booking.total_amount)
  const received = rupees(booking.amount_paid)
  const balance = Number(booking.total_amount) - Number(booking.amount_paid)
  const receiptDue = Number(booking.advance_status === 'PAY_AT_VENUE' ? booking.total_amount : booking.amount_to_pay)
  const [cancelLater, setCancelLater] = useState(false)
  const closed = ['EXPIRED','CANCELLED'].includes(booking.booking_status)
  const open = openStates.includes(booking.booking_status)
  const move = booking.booking_status === 'CONFIRMED'
  const closedReceiptHelp = booking.review_may_retain
    ? '. Booking stays closed, apply the agreed cancellation rule'
    : '. Booking stays closed, return the money'
  const paymentText: Record<string, string> = {
    PAY_AT_VENUE: Number(booking.total_amount) > 0 ? total + ' to pay at the visit' : 'Free',
    AWAITING: 'Waiting for payment of ' + requested,
    CLAIMED: 'Customer says they paid ' + requested,
    RECEIVED: booking.refund_resolution === 'refunded' ? 'Money returned' : received + ' received',
    NOT_RECEIVED: 'Payment of ' + requested + ' not received',
  }
  const refundInstruction = booking.advance_status === 'CLAIMED'
    ? (booking.review_may_retain
      ? 'Did this payment arrive? If yes, apply the rule the customer accepted. If not, close this.'
      : 'Did this payment arrive? If yes, return it. If not, close this.')
    : booking.can_retain ? 'The cancellation rule the customer accepted applies.'
      : 'Return ' + received + ' to the customer.'
  const acceptPayment = receiptDue > 0 && (
    (['CLAIMED', 'PAY_AT_VENUE'].includes(booking.advance_status) &&
      ['CONFIRMED','PAYMENT_UNDER_REVIEW'].includes(booking.booking_status))
    || (booking.advance_status === 'AWAITING' &&
      ['PENDING_PAYMENT', 'PAYMENT_UNDER_REVIEW', 'EXPIRED', 'CANCELLED'].includes(booking.booking_status))
    || (booking.advance_status === 'CLAIMED' && booking.refund_due)
    || (booking.advance_status === 'NOT_RECEIVED' && closed && Number(booking.amount_to_pay) > 0)
  )
  const rejectPayment = ['AWAITING', 'CLAIMED'].includes(booking.advance_status)
    && ['CONFIRMED', 'PENDING_PAYMENT', 'PAYMENT_UNDER_REVIEW', 'EXPIRED'].includes(booking.booking_status)
  const receiptText = 'Payment received (' + (booking.advance_status === 'PAY_AT_VENUE' ? total : requested) + ')'
    + (closed ? closedReceiptHelp : '')
  const showCheck = acceptPayment && (booking.advance_status !== 'PAY_AT_VENUE' || !booking.can_mark_attendance)
  const attendanceReady = move && booking.can_mark_attendance
  const groupClass = booking.batch_schedule_id && (booking.seats ?? 1) > 1
  const base = '/dashboard/bookings/' + booking.id

  function draft(kind: MessageKind | undefined) {
    if (!kind) return
    setMore(false)
    setMessageKind(kind)
  }
  function moveBooking() {
    setMore(false)
    setEditing(booking.id)
  }

  return <article className="panel">
    <div className="flex flex-wrap items-start justify-between gap-2">
      <div className="min-w-0">
        <h2 className="break-words">{compact ? <Link className="inline-flex min-h-11 items-center" to={base}>{booking.customer_name}</Link> : booking.customer_name}</h2>
        <p className="text-sm">{whenText(booking.booking_date,booking.start_time)}–{displayTime(booking.end_time)}</p>
      </div>
      <div className="flex flex-wrap gap-1">
        <span className="tag">{bookingStatusLabels[booking.booking_status]}</span>
        {booking.is_demo && <span className="tag">Free trial</span>}
      </div>
    </div>
    <p className="mt-2 break-words">{booking.service_title}{booking.staff_name && ' · ' + booking.staff_name}</p>
    {!compact && <>
      {Boolean(booking.appointment_items?.length) && <ul className="my-2 space-y-1 text-sm">
        {booking.appointment_items?.map((item, index) => <li key={index}>{item.label} · {rupees(item.price)} · {item.minutes} min</li>)}
      </ul>}
      <p className="text-sm">{booking.source === 'OWNER' ? 'Added by you' : booking.source === 'PLAN' ? 'Booked with a plan' : 'Booked from your store'}</p>
      {booking.person_name && booking.client_name && booking.person_name !== booking.client_name &&
        <p>For {booking.person_name}. Booked by {booking.client_name}.</p>}
      {(booking.seats ?? 1) > 1 && <p>{booking.seats} people</p>}
      <div className="my-4 grid grid-cols-4 gap-2 text-center text-sm">
        <a href={'tel:+' + phoneNumber(booking.customer_phone)} className="booking-round"><Phone size={18}/>Call</a>
        <a href={'https://wa.me/' + phoneNumber(booking.customer_phone)} className="booking-round" target="_blank" rel="noopener noreferrer"><MessageCircle size={18}/>Chat</a>
        <button type="button" className="booking-round" disabled={!move || disabled} onClick={moveBooking}><MoveRight size={18}/>Move</button>
        <button type="button" className="booking-round" onClick={() => setMore(true)}><Ellipsis size={18}/>More</button>
      </div>
    </>}
    <p className="mt-1 break-words text-sm text-[#68756e]">{booking.booking_reference}</p>
    {!compact && booking.auto_message && <p className="mt-1 text-sm text-[#68756e]">WhatsApp message: {autoMessageLabels[booking.auto_message.status]}</p>}
    {booking.advance_status === 'CLAIMED' && <p className="mt-3 rounded-lg bg-[#fff8e9] p-3 text-sm text-[#614819]">Check your bank or UPI app before you accept this payment.</p>}
    {compact ? <div className="mt-3 grid grid-cols-2 gap-2">
      <Link className="primary" to={base}>Open booking</Link>
      <button className="secondary" type="button" onClick={() => setMore(true)}>More</button>
    </div> : showCheck ? <div className="my-3 grid gap-2 sm:grid-cols-2">
      <button className="primary" disabled={disabled} onClick={() => void paymentAction(booking, 'received')}>{busy ? 'Saving…' : receiptText}</button>
      {rejectPayment && <button className="secondary" disabled={disabled} onClick={() => void paymentAction(booking, 'not-received')}>Payment not received</button>}
    </div> : attendanceReady ? <div className="my-3 grid gap-2 sm:grid-cols-2">
      <button className="primary" disabled={disabled} onClick={() => setFinish(true)}>Done</button>
      <button className="secondary" disabled={disabled} onClick={() => setFinish(false)}>Didn't come</button>
    </div> : groupClass && ['CONFIRMED','COMPLETED','NO_SHOW'].includes(booking.booking_status)
      ? <Link className="primary my-3" to={'/dashboard/classes/' + booking.batch_schedule_id + '/' + booking.booking_date}>
        Open class attendance
      </Link> : null}
    <div className="mt-4">
      {!compact && <h3 className="font-bold">Money</h3>}
      <p className="text-sm">Total {total} · Received {received}{!compact && ' · Left to pay ' + rupees(Math.max(0,balance))}</p>
      <p className="mt-1">{paymentText[booking.advance_status]}</p>
      {booking.refund_resolution === 'retained' && <p>Money kept, as per the rule the customer accepted</p>}
      {booking.refund_due && <p className="mt-2 font-semibold">{refundInstruction}</p>}
      {booking.reference_used_before && <p className="mt-2 rounded-xl bg-[#fff8e9] p-3 text-[#614819]">This UPI reference was also used on another booking. Check carefully.</p>}
      {booking.payment_txn_ref && <p className="break-words text-sm">UPI reference given by customer: {booking.payment_txn_ref}</p>}
      {!compact && booking.money?.map(entry => <div key={entry.id} className="flex flex-wrap items-center gap-2 text-sm"><p>
        {whenText(entry.received_on, '').replace(/, $/, '')} · {rupees(entry.amount)} · {paymentMethod(entry.method)}
      </p>{entry.can_void && <button className="secondary" disabled={disabled}
        onClick={() => void actions.voidMoney(booking, entry.id)}>Entered by mistake</button>}</div>)}
    </div>
    {!compact && <div className="mt-4 space-y-2">
      {booking.customer_note && <p className="break-words">Customer note · {booking.customer_note}</p>}
      {!!Object.keys(booking.intake_responses ?? {}).length && <details><summary>Intake answers</summary>
        {Object.entries(booking.intake_responses ?? {}).map(([key,value]) => <p key={key} className="break-words">{key} · {String(value)}</p>)}
      </details>}
      {booking.plan_name && <p>Plan · {booking.plan_name}</p>}
      {booking.next_visit_on && <p>Next visit · {booking.next_visit_on}</p>}
      {!!booking.series_visits?.length && <div><h3 className="font-bold">Other bookings in this series</h3>
        {booking.series_visits.map(item => <Link className="block min-h-11 underline" key={item.id}
          to={'/dashboard/bookings/' + item.id}>{whenText(item.date,item.start)} · {bookingStatusLabels[item.status]}</Link>)}
      </div>}
    </div>}
    {more && <Sheet title="More booking actions" onClose={() => setMore(false)}>
      <div className="grid gap-2">
        {compact && move && <button className="secondary" disabled={disabled} onClick={moveBooking}>Reschedule</button>}
        {booking.again_url && <a className="secondary" href={booking.again_url} rel="noreferrer" target="_blank">Book again</a>}
        {open && !booking.client_plan_id && <button className="secondary" disabled={disabled}
          onClick={() => { setMore(false); setChangePerson(true) }}>Change who comes</button>}
        {booking.can_request_review && <button className="secondary" disabled={disabled}
          onClick={() => { setMore(false); setMessageKind('REVIEW') }}>Ask for a review</button>}
        {booking.can_correct && <button className="secondary" disabled={disabled}
          onClick={() => void actions.undo(booking)}>Undo attendance</button>}
        {booking.can_correct && <button className="secondary" disabled={disabled} onClick={() => void attendance(booking, booking.booking_status === 'NO_SHOW')}>Correct to {booking.booking_status === 'NO_SHOW' ? 'attended' : 'no-show'} (within 24 hours)</button>}
        {compact && attendanceReady && <>
          <button className="secondary" disabled={disabled} onClick={() => void attendance(booking, true)}>Mark attended</button>
          <button className="secondary" disabled={disabled} onClick={() => void attendance(booking, false)}>Mark no-show</button>
        </>}
        {acceptPayment && (compact || !showCheck) && <button className="secondary" disabled={disabled} onClick={() => void paymentAction(booking, 'received')}>{receiptText}</button>}
        {rejectPayment && (compact || !showCheck) && <button className="secondary" disabled={disabled} onClick={() => void paymentAction(booking, 'not-received')}>Payment not received</button>}
        {booking.can_retain && <button className="secondary" disabled={disabled} onClick={() => void paymentAction(booking, 'retained')}>Keep the money (customer accepted this rule)</button>}
        {booking.advance_status === 'RECEIVED' && ['CONFIRMED','COMPLETED'].includes(booking.booking_status) &&
          balance > 0 && <button className="secondary" disabled={disabled} onClick={() => void paymentAction(booking, 'balance')}>Remaining {rupees(balance)} received</button>}
        {booking.refund_due && <>
          <button className="secondary" disabled={disabled} onClick={() => void paymentAction(booking, 'refunded')}>Money returned</button>
          {booking.advance_status === 'CLAIMED' && <button className="secondary" disabled={disabled} onClick={() => void paymentAction(booking, 'not_received')}>Payment never arrived</button>}
        </>}
        {booking.can_send_reminder && <button className="secondary" disabled={!online} onClick={() => draft('REMINDER')}>Send reminder</button>}
        {booking.can_message && (booking.pending_message_kind || booking.last_message_kind) && <button className="secondary" disabled={!online}
          onClick={() => draft(booking.pending_message_kind ?? booking.last_message_kind ?? undefined)}>
          {booking.pending_message_kind ? 'Send message' : 'Send message again'}
        </button>}
        {booking.can_send_payment_link && <button className="secondary" disabled={!online} onClick={() => draft('PAYMENT_LINK')}>Send payment link</button>}
        {open && <PrivateLink id={booking.id}/>}
        {booking.can_message && <button className="secondary" disabled={disabled} onClick={() => void stopUpdates(booking)}>Customer does not want messages</button>}
        {open && <button className="secondary" disabled={disabled} onClick={() => {setMore(false); setCancelLater(false); setChoosingCancel(booking.id)}}>Cancel booking</button>}
      </div>
    </Sheet>}
    {messageKind && <MessageSheet phone={booking.customer_phone} id={booking.id} kind={messageKind} name={booking.customer_name}
      onClose={() => setMessageKind(undefined)} onTaskChanged={reload}/>}
    {editing === booking.id && move && <Sheet title="Move booking" onClose={() => setEditing('')}>
      <OwnerReschedule booking={booking} onClose={() => setEditing('')} onDone={() => {setEditing(''); reload()}}/>
    </Sheet>}
    {changePerson && <Sheet title="Change who comes" onClose={() => setChangePerson(false)}>
      <form className="grid gap-3 py-3" onSubmit={async event => {
        event.preventDefault()
        const name = new FormData(event.currentTarget).get('name')
        if (await actions.changePerson(booking, String(name))) setChangePerson(false)
      }}>
        <label>Their name<input name="name" required minLength={2} maxLength={160}
          defaultValue={booking.person_name ?? booking.customer_name}/></label>
        <button className="primary" disabled={disabled}>Save</button>
      </form>
    </Sheet>}
    {finish !== undefined && <FinishVisitSheet booking={booking} attended={finish} onDone={reload} onClose={() => setFinish(undefined)}/>}
    {choosingCancel === booking.id && open && <Sheet title="Who is cancelling?" onClose={() => setChoosingCancel('')}>
      {booking.series_id && <label className="my-4 flex gap-2"><input type="checkbox"
        checked={cancelLater} onChange={event => setCancelLater(event.target.checked)}/>This and all later visits</label>}
      <div className="grid gap-2">
        <button className="primary" disabled={disabled} onClick={() => void cancel(booking, 'CUSTOMER_REQUEST', cancelLater)}>The customer asked to cancel</button>
        <button className="secondary" disabled={disabled} onClick={() => void cancel(booking, 'BUSINESS', cancelLater)}>We need to cancel</button>
        <button className="secondary" disabled={disabled} onClick={() => setChoosingCancel('')}>Keep booking</button>
      </div>
    </Sheet>}
  </article>
}
