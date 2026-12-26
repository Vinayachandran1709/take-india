import { useState } from 'react'

import type { MessageKind } from '../lib/types'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import { MessageSheet } from './MessageSheet'

type Task = { id: string; booking_id: string; kind: MessageKind; customer_name: string; service_title: string; when: string }
const labels: Partial<Record<MessageKind, string>> = {
  CONFIRMED: 'Booking confirmed', MOVED: 'Booking moved',
  CANCELLED_BY_BUSINESS: 'Booking cancelled', CANCELLED_AS_ASKED: 'Booking cancelled',
  PAYMENT_NOT_RECEIVED: 'Payment not found',
}

export function MessagesToSend() {
  const { data, reload } = useDashboardQuery<{ items: Task[]; total: number }>('/merchants/me/message-tasks')
  const [current, setCurrent] = useState<Task>()
  return <>
    {!!data?.total && <section className="panel mt-6">
    <h2 className="text-xl font-bold">Messages to send ({data.total})</h2>
    <ul className="mt-4 divide-y divide-[#dce4df]">{data.items.map(task => <li key={task.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
      <div><p className="font-semibold">{task.customer_name} · {task.service_title}</p>
        <p className="text-sm">{labels[task.kind]} · {task.when}</p></div>
      <button className="secondary min-h-11" onClick={() => setCurrent(task)}>Send</button>
    </li>)}</ul>
    </section>}
    {current && <MessageSheet id={current.booking_id} kind={current.kind} name={current.customer_name}
      onClose={() => setCurrent(undefined)} onTaskChanged={reload} />}
  </>
}
