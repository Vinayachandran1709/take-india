import { displayTime } from '../lib/time'
import { TimeInput } from '../components/TimeInput'
import { Plus, Trash2 } from 'lucide-react'
import { type FormEvent, useState } from 'react'

import { ClassRoster } from '../components/ClassRoster'
import { StaffHours } from '../components/WorkingWindows'
import { ScheduleExceptions } from '../components/ScheduleExceptions'
import { api, errorMessage } from '../lib/api'
import type { BatchSchedule, Service, Staff } from '../lib/types'
import { useDashboardQuery } from '../lib/useDashboardQuery'

const days = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']

export function SchedulesPage() {
  const serviceQuery = useDashboardQuery<Service[]>('/services')
  const staffQuery = useDashboardQuery<Staff[]>('/staff')
  const services = serviceQuery.data?.filter(item => item.booking_mode === 'BATCH' && item.is_active) ?? []
  const staff = staffQuery.data ?? []
  const [chosenService, setServiceId] = useState('')
  const serviceId = services.some(item => item.id === chosenService) ? chosenService : services[0]?.id ?? ''
  const scheduleQuery = useDashboardQuery<BatchSchedule[]>(serviceId ? `/services/${serviceId}/batch-schedules` : '/services', {}, Boolean(serviceId))
  const schedules = serviceId ? scheduleQuery.data ?? [] : []
  const [actionError, setError] = useState('')
  const error = actionError || serviceQuery.error || staffQuery.error || scheduleQuery.error
  async function reload() { scheduleQuery.reload() }
  async function add(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const formElement = event.currentTarget; const form = new FormData(formElement); try { await api.post(`/services/${serviceId}/batch-schedules`, { day_of_week: Number(form.get('day')), start_time: form.get('start'), end_time: form.get('end'), max_capacity: Number(form.get('capacity')), staff_member_id: form.get('teacher') || null }); formElement.reset(); await reload() } catch (requestError) { setError(errorMessage(requestError)) } }
  if (!serviceQuery.data || !staffQuery.data) return <div className="mx-auto max-w-5xl"><h1 className="text-3xl font-bold">Class schedules</h1>{error ? <p role="alert">{error}</p> : <div role="status" aria-label="Loading schedules" className="panel mt-6 h-48 animate-pulse" />}</div>
  return <div className="mx-auto max-w-5xl"><h1 className="text-3xl font-bold tracking-tight">Class schedules</h1><p className="mt-2 text-[#68756e]">Define recurring weekly sessions. Times are merchant-local.</p><section className="panel mt-6">
    <h2>Staff hours and breaks</h2>
    {staff.filter(member => member.is_active).map(member => <StaffHours key={member.id} member={member} onSaved={staffQuery.reload} />)}
    {!staff.some(member => member.is_active) && <p>Add staff in Services to set individual hours.</p>}
  </section><ScheduleExceptions /><section className="panel mt-8">{services.length === 0 ? <p className="text-[#68756e]">Create a class service first.</p> : <><label>Class service<select value={serviceId} onChange={(event) => setServiceId(event.target.value)}>{services.map((service) => <option key={service.id} value={service.id}>{service.title}</option>)}</select></label><form onSubmit={add} className="mt-6 grid gap-3 sm:grid-cols-4"><label>Day<select name="day">{days.map((day, index) => <option key={day} value={index}>{day}</option>)}</select></label><label>Starts<TimeInput required name="start" /></label><label>Ends<TimeInput required name="end" /></label><label>Capacity<input required name="capacity" type="number" min="1" /></label><label>Teacher<select aria-label="Schedule teacher" name="teacher"><option value="">No assigned teacher</option>{staff.filter((member) => member.is_active).map((member) => <option key={member.id} value={member.id}>{member.name}</option>)}</select></label>{error && <p role="alert" className="sm:col-span-4 text-sm text-red-700">{error}</p>}<button className="primary sm:col-span-4"><Plus size={17} /> Add schedule</button></form><div className="mt-6 space-y-2">{schedules.map((schedule) => <div key={schedule.id} className="flex items-center justify-between rounded-xl bg-[#f5f7f5] p-4"><div><p className={schedule.is_active ? 'font-semibold' : 'line-through'}>{schedule.one_off_date ?? days[schedule.day_of_week]} · {displayTime(schedule.start_time)}–{displayTime(schedule.end_time)}</p><p className="text-xs text-[#68756e]">Capacity {schedule.max_capacity} · {staff.find((member) => member.id === schedule.staff_member_id)?.name ?? 'No assigned teacher'}</p><ClassRoster scheduleId={schedule.id} capacity={schedule.max_capacity} /><ScheduleTemplateEditor key={JSON.stringify(schedule)} schedule={schedule} serviceId={serviceId} staff={staff} onSaved={reload} /></div>{schedule.is_active && <button className="icon-button" aria-label={`Disable session ${displayTime(schedule.start_time)}`} onClick={async () => { try { await api.delete(`/services/${serviceId}/batch-schedules/${schedule.id}`); await reload() } catch (error) { setError(errorMessage(error)) } }}><Trash2 size={16} /> Disable</button>}</div>)}</div></>}</section></div>
}

function ScheduleTemplateEditor({ schedule, serviceId, staff, onSaved }: {
  schedule: BatchSchedule; serviceId: string; staff: Staff[]; onSaved: () => Promise<void>
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  if (schedule.one_off_date) return null
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    setBusy(true); setError('')
    try {
      await api.patch(`/services/${serviceId}/batch-schedules/${schedule.id}`, {
        day_of_week: Number(values.get('day')), start_time: values.get('start'),
        end_time: values.get('end'), max_capacity: Number(values.get('capacity')),
        staff_member_id: values.get('teacher') || null, is_active: values.has('active'),
      })
      await onSaved()
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }
  return <details className="mt-3"><summary className="cursor-pointer font-semibold">{schedule.is_active ? 'Edit schedule' : 'Disabled schedule · edit or reactivate'}</summary>
    <p className="mt-2 text-sm">Historical bookings are retained. Upcoming bookings or exceptions require the existing reviewed exception workflow.</p>
    <form onSubmit={save} className="mt-3 grid gap-3 sm:grid-cols-2"><fieldset disabled={busy} className="contents">
      <label>Day<select name="day" defaultValue={schedule.day_of_week}>{days.map((day, index) => <option key={day} value={index}>{day}</option>)}</select></label>
      <label>Starts<TimeInput name="start" required defaultValue={schedule.start_time} /></label>
      <label>Ends<TimeInput name="end" required defaultValue={schedule.end_time} /></label>
      <label>Capacity<input type="number" name="capacity" min={1} required defaultValue={schedule.max_capacity} /></label>
      <label>Teacher<select name="teacher" defaultValue={schedule.staff_member_id ?? ''}><option value="">No assigned teacher</option>{staff.filter(member => member.is_active || member.id === schedule.staff_member_id).map(member => <option key={member.id} value={member.id}>{member.name}</option>)}</select></label>
      <label><input type="checkbox" name="active" defaultChecked={schedule.is_active} /> Active schedule</label>
      <button className="secondary">Save schedule</button>
      {error && <p role="alert">{error}</p>}
    </fieldset></form>
  </details>
}
