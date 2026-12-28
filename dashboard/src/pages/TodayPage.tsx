import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { SetupNotice } from '../components/SetupNotice'
import { FinishVisitSheet } from '../components/FinishVisitSheet'
import { api, errorMessage } from '../lib/api'
import { useConfirm } from '../lib/confirm'
import { useOnline } from '../lib/connection'
import { rupees } from '../lib/money'
import { useQuickAdd } from '../lib/quick-add'
import { useSession } from '../lib/session'
import { displayTime } from '../lib/time'
import type { OwnerBooking } from '../lib/types'
import { useBookingCardActions } from '../lib/useBookingCardActions'
import { useDashboardQuery } from '../lib/useDashboardQuery'

type ClassCard = { id: string; name: string; teacher: string | null; start_time: string;
  end_time: string; seats: number; capacity: number; unmarked: number | null }
type Attention = { id: string; kind: 'payment' | 'plan_payment' | 'refund' | 'plan_request';
  name: string; description: string; amount: string; day?: string; at?: string; reference?: string; due_id?: string }
type Daily = { date: string; today: string; tomorrow: string; today_count: number; tomorrow_count: number;
  visits: OwnerBooking[]; classes: ClassCard[]; attention: Attention[]; attention_count: number;
  closed: { id: string; start_time: string | null; end_time: string | null }[];
  cancelled: number; show_staff: boolean; follow_up: Record<string, number>; total: number }

const followUp = [
  ['messages', 'Messages to send', 'messages'], ['reminders', 'Reminders for tomorrow', 'reminders'],
  ['next-visits', 'Next visits due', 'next-visits'], ['fees', 'Fees due', 'fees'],
  ['trials', 'Trials to follow up', 'trials'], ['not-seen', 'Not seen for 7 days', 'not-seen'],
]

function tag(visit: OwnerBooking) {
  if (visit.booking_status === 'COMPLETED') return 'Done'
  if (visit.booking_status === 'NO_SHOW') return "Didn't come"
  if (visit.booking_status === 'CANCELLED') return 'Cancelled'
  if (visit.is_demo) return 'Free trial'
  if (visit.client_plan_id) return 'Plan'
  if (visit.advance_status === 'CLAIMED') return 'Checking'
  if (Number(visit.amount_paid) >= Number(visit.total_amount)) return 'Paid'
  if (Number(visit.amount_paid) > 0) return 'Advance paid'
  return 'Pay at visit ' + rupees(visit.total_amount)
}

export function TodayPage() {
  const { merchant } = useSession()
  const [day, setDay] = useState<string>()
  const [offset, setOffset] = useState(0)
  const [query] = useSearchParams()
  const expanded = query.has('attention')
  const [attentionOffset, setAttentionOffset] = useState(0)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const [finish, setFinish] = useState<{ booking: OwnerBooking; attended: boolean }>()
  const confirm = useConfirm()
  const add = useQuickAdd()
  const online = useOnline()
  const q = useDashboardQuery<Daily>('/merchants/me/today', {
    date: day, offset, attention_offset: expanded ? attentionOffset : undefined,
  })
  const actions = useBookingCardActions(q.reload)
  const reload = q.reload
  useEffect(() => {
    const id = window.setInterval(() => {
      if (document.visibilityState === 'visible' && navigator.onLine) reload()
    }, 60_000)
    return () => window.clearInterval(id)
  }, [reload])
  useEffect(() => {
    if (!saved) return
    const id = window.setTimeout(() => setSaved(''), 3500)
    return () => window.clearTimeout(id)
  }, [saved])
  const daily = q.data

  async function payment(card: Attention, received: boolean) {
    const plan = card.kind === 'plan_payment'
    if (busy || !online || (plan && !card.due_id) || !(await confirm(received
      ? 'I checked my bank or UPI app. The payment was received.'
      : plan ? 'Payment not received. Close this payment request?' : 'Payment not received. Cancel this booking?')).confirmed) return
    const endpoint = plan ? '/merchants/me/plans/' + card.id + '/decision'
      : '/merchants/me/bookings/' + card.id + '/payment/' + (received ? 'received' : 'not-received')
    setBusy(card.id); setError('')
    try {
      await api.post(endpoint, plan ? { action: received ? 'RECEIVED' : 'NOT_RECEIVED', due_id: card.due_id }
        : received ? { received: true } : {})
      setSaved(received ? 'Payment recorded.' : 'Payment marked not received.')
      q.reload()
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy('') }
  }

  const timeline = [
    ...(daily?.visits ?? []).map(item => ({ kind: 'visit' as const, at: item.start_time, item })),
    ...(daily?.classes ?? []).map(item => ({ kind: 'class' as const, at: item.start_time, item })),
    ...(daily?.closed ?? []).map(item => ({ kind: 'closed' as const, at: item.start_time ?? '00:00', item })),
  ].sort((a, b) => a.at.localeCompare(b.at) || a.item.id.localeCompare(b.item.id))

  return <div className="mx-auto max-w-5xl space-y-4">
    <h1 className="text-3xl font-bold">Today</h1>
    {!online && daily && q.savedAt && <p role="status" className="rounded-xl bg-[#fff8e9] p-4">
      No internet. Showing the list from {new Intl.DateTimeFormat('en-IN', {
        hour: 'numeric', minute: '2-digit', timeZone: merchant?.timezone,
      }).format(q.savedAt)}.
    </p>}
    {q.error && online && <p role="alert" className="text-red-700">{q.error}</p>}
    {(actions.error || error) && <p role="alert" className="text-red-700">{actions.error || error}</p>}
    {!daily && !q.error && <p role="status">Loading your day…</p>}
    {daily && <>
      <div className="grid grid-cols-2 gap-2" aria-label="Choose the day">
        {([['Today', daily.today, daily.today_count], ['Tomorrow', daily.tomorrow, daily.tomorrow_count]] as const)
          .map(([label, date, count]) => <button key={date} type="button" aria-pressed={daily.date === date}
            className={daily.date === date ? 'primary' : 'secondary'}
            onClick={() => {setDay(date); setOffset(0)}}>{label} · {count}</button>)}
      </div>
      {(daily.attention.length > 0 || expanded) && <section aria-labelledby="today-attention" className="panel border-[#f2a92f]">
        <h2 id="today-attention">Needs you</h2>
        {!daily.attention.length && <p>Nothing to check on this page.</p>}
        <ul className="mt-3 divide-y divide-[#dce4df]">{daily.attention.map(item => {
          const isBooking = item.kind === 'payment' || item.kind === 'refund'
          const label = item.kind === 'payment' || item.kind === 'plan_payment'
            ? 'Payment to check' : item.kind === 'plan_request' ? 'New plan request' : 'Money to return'
          return <li key={item.kind + item.id} className="py-3">
            <span className="tag">{label}</span>
            <p className="mt-2 font-bold">{item.name} · {rupees(item.amount)}</p>
            <p>{item.description}{item.at ? ' · ' + displayTime(item.at) : ''}</p>
            {item.reference && <p className="text-sm">UPI reference {item.reference}</p>}
            {item.kind === 'payment' || item.kind === 'plan_payment' ? <div className="mt-3">
              <p className="mb-2 text-sm">Check your bank or UPI app first.</p>
              <div className="grid grid-cols-2 gap-2">
                <button className="primary" disabled={!online || !!busy} onClick={() => void payment(item,true)}>
                  {busy === item.id ? 'Saving…' : 'Received'}
                </button>
                <button className="secondary" disabled={!online || !!busy} onClick={() => void payment(item,false)}>Not received</button>
              </div>
            </div>
              : <Link className="primary mt-3" to={'/dashboard/' + (isBooking ? 'bookings/' : 'plans/') + item.id}>Open</Link>}
          </li>
        })}</ul>
        {!expanded && daily.attention_count > 3 && <Link className="secondary mt-2" to="/dashboard?attention=1">See all</Link>}
        {expanded && <div className="mt-3 flex flex-wrap gap-2">
          <Link className="secondary" onClick={()=>setAttentionOffset(0)} to="/dashboard">Show fewer</Link>
          {(daily.attention_count > 25 || attentionOffset > 0) && <>
            <button className="secondary" disabled={!attentionOffset}
              onClick={()=>setAttentionOffset(value=>value-25)}>Previous payments and requests</button>
            <button className="secondary" disabled={attentionOffset+25>=daily.attention_count}
              onClick={()=>setAttentionOffset(value=>value+25)}>Next payments and requests</button>
          </>}
        </div>}
      </section>}
      {!timeline.length && <section className="panel">
        <p>{daily.date === daily.today ? 'No visits today.' : 'No visits tomorrow.'}</p>
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          <button className="primary" disabled={!online} onClick={() => add?.()}>Quick add</button>
          <Link className="secondary" to="/dashboard/share#free-times">Share free times</Link>
        </div>
      </section>}
      {!!timeline.length && <ol className="space-y-3">{timeline.map(row => {
        if (row.kind === 'closed') return <li key={'closed:' + row.item.id} className="rounded-xl bg-[#eaecea] p-4">
          {row.item.start_time && row.item.end_time
            ? 'Closed ' + displayTime(row.item.start_time) + ' to ' + displayTime(row.item.end_time)
            : 'Closed all day'}
        </li>
        if (row.kind === 'class') {
          const item = row.item
          return <li key={'class:' + item.id} className="panel">
            <Link to={'/dashboard/classes/' + item.id + '/' + daily.date} className="block min-h-11">
              <p className="text-sm">{displayTime(item.start_time)}</p>
              <h2>{item.name}</h2>
              {item.teacher && <p>{item.teacher}</p>}
              <p>{item.seats} of {item.capacity} seats{item.unmarked == null ? '' : ' · ' + item.unmarked + ' to mark'}</p>
            </Link>
          </li>
        }
        const item = row.item
        const ended = ['COMPLETED','NO_SHOW'].includes(item.booking_status)
        const number = item.customer_phone.replace(/\D/g, '')
        return <li key={'visit:' + item.id} className={'panel ' + (ended ? 'bg-[#f4f7f5]' : '')}>
          <p className="text-sm">{displayTime(item.start_time)}</p>
          <Link className="flex min-h-11 flex-wrap items-start justify-between gap-x-3 gap-y-2" to={'/dashboard/bookings/' + item.id}>
            <h2 className="min-w-0 max-w-full [overflow-wrap:anywhere]">{item.customer_name}</h2>
            <span className="tag max-w-full break-words">{tag(item)}</span>
          </Link>
          <p className="break-words">{item.service_title}{daily.show_staff && item.staff_name ? ' · ' + item.staff_name : ''}</p>
          {!ended && item.booking_status === 'CONFIRMED' && <div className="mt-3 grid grid-cols-2 gap-2">
            {item.can_mark_attendance ? <>
              <button className="primary" disabled={!online || !!actions.busy} onClick={() => setFinish({ booking: item, attended: true })}>Done</button>
              <button className="secondary" disabled={!online || !!actions.busy} onClick={() => setFinish({ booking: item, attended: false })}>Didn't come</button>
            </> : <>
              <a className="primary" href={'tel:+' + number}>Call</a>
              <a className="secondary" href={'https://wa.me/' + number} target="_blank" rel="noopener noreferrer">Chat</a>
            </>}
          </div>}
        </li>
      })}</ol>}
      {daily.total > 50 && <nav aria-label="Visits pages" className="flex justify-between">
        <button className="secondary" disabled={!offset} onClick={() => setOffset(value => value - 50)}>Previous</button>
        <button className="secondary" disabled={offset + 50 >= daily.total} onClick={() => setOffset(value => value + 50)}>Next</button>
      </nav>}
      {!!daily.cancelled && <Link className="flex min-h-11 items-center underline" to={'/dashboard/bookings?status=CANCELLED&date=' + daily.date}>
        {daily.cancelled} cancelled {daily.date === daily.today ? 'today' : 'tomorrow'}
      </Link>}
      {followUp.some(([key]) => daily.follow_up[key] > 0) && <section className="panel" aria-labelledby="today-follow-up">
        <h2 id="today-follow-up">Follow up</h2>
        {followUp.filter(([key]) => daily.follow_up[key] > 0).map(([key, label, tab]) =>
          <Link key={key} to={'/dashboard/follow-up?tab=' + tab} className="flex min-h-11 items-center justify-between gap-2">
            {label}<span>{daily.follow_up[key]}</span>
          </Link>)}
      </section>}
    </>}
    <SetupNotice/>
    {finish && <FinishVisitSheet {...finish} onDone={q.reload} onClose={() => setFinish(undefined)}/>}
    {saved && <p role="status" className="owner-save-status">{saved}</p>}
  </div>
}
