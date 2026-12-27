import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { api, errorMessage } from '../lib/api'
import { useConfirm } from '../lib/confirm'
import { useOnline } from '../lib/connection'
import { useQuickAdd } from '../lib/quick-add'
import { whenText } from '../lib/time'
import { useDashboardQuery } from '../lib/useDashboardQuery'

type Mark = 'PRESENT' | 'ABSENT'
type Row = { id: string; kind: 'student' | 'guest' | 'booking'; customer_id: string;
  name: string; detail: string; editable: boolean; fee_due?: boolean; mark: Mark | null }
type Class = { name: string; day: string; start_time: string; end_time: string; service_id: string;
  teacher?: string; seats: number; capacity: number; present: number; absent: number;
  unmarked: number; fees: number; closed: boolean; editable: boolean; roster: Row[] }

export function ClassPage() {
  const { scheduleId, date } = useParams()
  const path = '/merchants/me/classes/' + scheduleId + '/' + date
  const q = useDashboardQuery<Class>(path, undefined, !!scheduleId && !!date)
  const data = q.data
  const openAdd = useQuickAdd()
  const confirm = useConfirm()
  const isOnline = useOnline()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function mark(rows: Row[], status: Mark) {
    if (busy || !isOnline) return
    setBusy(true); setError('')
    try {
      await api.post(path + '/marks', { changes: rows.map(({kind, id}) => ({kind,id,status})) })
      q.reload()
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }
  if (!data) return <p role={q.error ? 'alert' : 'status'}>{q.error || 'Loading class…'}</p>
  if (data.closed) return <section className="panel"><h1>{data.name}</h1><p>Class cancelled.</p></section>
  const unmarked = data.roster.filter(item => !item.mark && item.editable)
  async function copyList() {
    try { await navigator.clipboard.writeText(data?.roster.map(row => row.name + ' · ' + (row.mark === 'PRESENT'
      ? 'Present' : row.mark === 'ABSENT' ? 'Absent' : 'To mark')).join('\n') ?? '') }
    catch { setError('Could not copy the list.') }
  }
  return <div className="mx-auto max-w-4xl space-y-4">
    <section className="panel"><h1>{data.name}</h1><p>{whenText(data.day, data.start_time)}{data.teacher && ' · ' + data.teacher}</p>
      <p>{data.seats} of {data.capacity} seats</p><p>{data.present} present · {data.absent} absent · {data.unmarked} to mark</p>
      <button className="primary mt-3" disabled={!isOnline} onClick={() => openAdd?.({
        serviceId: data.service_id, day: data.day, batchId: scheduleId, batchStart: data.start_time,
      })}>Add walk-in student</button></section>
    {error && <p role="alert" className="text-red-700">{error}</p>}
    <ul className="space-y-2">{data.roster.map(row => <li className="panel" key={row.kind + row.id}>
      <Link to={'/dashboard/clients/' + row.customer_id} className="font-bold underline">{row.name}</Link>
      <p className={row.fee_due ? 'text-amber-800' : ''}>{row.detail}</p>
      {data.editable && row.editable ? <div className="mt-3 grid grid-cols-2 gap-2">
        {(['PRESENT','ABSENT'] as const).map(value => <button key={value} disabled={busy || !isOnline}
          className={row.mark === value ? 'primary' : 'secondary'} aria-pressed={row.mark === value}
          onClick={() => void mark([row], value)}>{value === 'PRESENT' ? 'Present' : 'Absent'}</button>)}</div>
        : row.mark && <p>{row.mark === 'PRESENT' ? 'Present' : 'Absent'}</p>}</li>)}</ul>
    {data.editable && unmarked.length > 0 && <button className="primary" disabled={busy || !isOnline} onClick={async () => {
      if ((await confirm('Mark the rest present?')).confirmed) await mark(unmarked, 'PRESENT')
    }}>Mark the rest present</button>}
    {!unmarked.length && <section className="panel"><p>{data.present} of {data.seats} came. {data.fees} fees are due.</p>
      <Link className="secondary" to="/dashboard/follow-up?tab=fees">See fees</Link>
      <button className="secondary" onClick={() => void copyList()}>Copy list</button></section>}
  </div>
}
