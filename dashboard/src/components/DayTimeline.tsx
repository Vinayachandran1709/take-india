import { useState } from 'react'
import { Link } from 'react-router-dom'

import { FinishVisitSheet } from './FinishVisitSheet'
import { useOnline } from '../lib/connection'
import { rupees } from '../lib/money'
import { displayTime } from '../lib/time'
import type { OwnerBooking } from '../lib/types'

type ClassCard = { id: string; name: string; teacher: string | null; start_time: string;
  end_time: string; seats: number; capacity: number; unmarked: number | null }
export type OwnerDay = {
  date: string; visits: OwnerBooking[]; classes: ClassCard[];
  closed: { id: string; start_time: string | null; end_time: string | null }[];
  show_staff: boolean; cancelled: number; total: number;
}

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

export function DayTimeline({ day, reload }: { day: OwnerDay; reload: () => void }) {
  const [finish, setFinish] = useState<{ booking: OwnerBooking; attended: boolean }>()
  const online = useOnline()
  const rows = [
    ...day.visits.map(item => ({ kind: 'visit' as const, at: item.start_time, item })),
    ...day.classes.map(item => ({ kind: 'class' as const, at: item.start_time, item })),
    ...day.closed.map(item => ({ kind: 'closed' as const, at: item.start_time ?? '00:00', item })),
  ].sort((first, second) => first.at.localeCompare(second.at) || first.item.id.localeCompare(second.item.id))

  if (!rows.length) return null
  return <>
    <ol className="space-y-3">{rows.map(row => {
        if (row.kind === 'closed') return <li key={'closed:' + row.item.id} className="rounded-xl bg-[#eaecea] p-4">
          {row.item.start_time && row.item.end_time
            ? 'Closed ' + displayTime(row.item.start_time) + ' to ' + displayTime(row.item.end_time)
            : 'Closed all day'}
        </li>
        if (row.kind === 'class') {
          const item = row.item
          return <li key={'class:' + item.id} className="panel">
            <Link to={'/dashboard/classes/' + item.id + '/' + day.date} className="block min-h-11">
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
          <p className="break-words">{item.service_title}{day.show_staff && item.staff_name ? ' · ' + item.staff_name : ''}</p>
          {!ended && item.booking_status === 'CONFIRMED' && <div className="mt-3 grid grid-cols-2 gap-2">
            {item.can_mark_attendance ? <>
              <button className="primary" disabled={!online} onClick={() => setFinish({ booking: item, attended: true })}>Done</button>
              <button className="secondary" disabled={!online} onClick={() => setFinish({ booking: item, attended: false })}>Didn't come</button>
            </> : <>
              <a className="primary" href={'tel:+' + number}>Call</a>
              <a className="secondary" href={'https://wa.me/' + number} target="_blank" rel="noopener noreferrer">Chat</a>
            </>}
          </div>}
        </li>
      })}</ol>
    {finish && <FinishVisitSheet {...finish} onDone={reload} onClose={() => setFinish(undefined)}/>}
  </>
}
