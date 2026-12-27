import { useNavigate } from 'react-router-dom'
import { Sheet } from '../components/Sheet'
import { useConfirm } from '../lib/confirm'
import { useSession } from '../lib/session'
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
  const { merchant } = useSession()
  const [workshop, setWorkshop] = useState(false)
  const [addWeekly, setAddWeekly] = useState(false)
  const [savingWeekly, setSavingWeekly] = useState(false)
  const navigate = useNavigate()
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
  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (savingWeekly) return
    const form = new FormData(event.currentTarget)
    setSavingWeekly(true); setError('')
    try {
      await api.post(`/services/${serviceId}/batch-schedules`, {
        day_of_week: Number(form.get('day')), start_time: form.get('start'),
        end_time: form.get('end'), max_capacity: Number(form.get('capacity')),
        staff_member_id: form.get('teacher') || null,
      })
      await reload()
      setAddWeekly(false)
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setSavingWeekly(false) }
  }
  if (!serviceQuery.data || !staffQuery.data) return <div className="mx-auto max-w-5xl"><h1 className="text-3xl font-bold">Class timetable</h1>{error ? <p role="alert">{error}</p> : <div role="status" aria-label="Loading schedules" className="panel mt-6 h-48 animate-pulse" />}</div>
  return <div className="mx-auto max-w-5xl"><h1 className="text-3xl font-bold tracking-tight">Class timetable</h1><p className="mt-2 text-[#68756e]">Define recurring weekly sessions. Times are merchant-local.</p>
    <button className="primary mt-3" onClick={() => setWorkshop(true)}>Add a one-day class</button>
    {workshop && <WorkshopSheet onClose={() => setWorkshop(false)} onSaved={(id, day) => {
      setWorkshop(false); serviceQuery.reload(); navigate('/dashboard/classes/' + id + '/' + day)
    }}/>}
    <section className="panel mt-6">
    <h2>Staff hours and breaks</h2>
    {staff.filter(member => member.is_active).map(member => <StaffHours key={member.id} member={member} onSaved={staffQuery.reload} />)}
    {!staff.some(member => member.is_active) && <p>Add staff in Services to set individual hours.</p>}
  </section><ScheduleExceptions /><section className="panel mt-8">{services.length === 0 ? <p className="text-[#68756e]">Create a class service first.</p> : <><label>Class service<select aria-label="Class service" value={serviceId} onChange={(event) => setServiceId(event.target.value)}>{services.map((service) => <option key={service.id} value={service.id}>{service.title}</option>)}</select></label><button className="primary mt-4" onClick={() => { setError(''); setAddWeekly(true) }}><Plus size={17}/>Add a weekly class</button>
    {addWeekly && <Sheet title="Add a weekly class" onClose={() => { if (!savingWeekly) setAddWeekly(false) }}><form onSubmit={add} className="grid gap-3 py-3"><label>Day<select aria-label="Day" name="day">{days.map((day, index) => <option key={day} value={index}>{day}</option>)}</select></label><label>Starts<TimeInput required name="start" /></label><label>Ends<TimeInput required name="end" /></label><label>Capacity<input required name="capacity" type="number" min="1" /></label><label>Teacher<select aria-label="Schedule teacher" name="teacher"><option value="">No assigned teacher</option>{staff.filter((member) => member.is_active).map((member) => <option key={member.id} value={member.id}>{member.name}</option>)}</select></label>{error && <p role="alert" className="sm:col-span-4 text-sm text-red-700">{error}</p>}<button className="primary" disabled={savingWeekly}>{savingWeekly ? 'Saving…' : 'Add schedule'}</button></form></Sheet>}
    {!addWeekly && error && <p role="alert" className="mt-2 text-red-700">{error}</p>}
    <div className="mt-6 space-y-2">{schedules.map((schedule) => <div key={schedule.id} className="flex items-center justify-between rounded-xl bg-[#f5f7f5] p-4"><div><p className={schedule.is_active ? 'font-semibold' : 'line-through'}>{schedule.one_off_date ?? days[schedule.day_of_week]} · {displayTime(schedule.start_time)}–{displayTime(schedule.end_time)}</p><p className="text-xs text-[#68756e]">Capacity {schedule.max_capacity} · {schedule.students ?? 0} students · {staff.find((member) => member.id === schedule.staff_member_id)?.name ?? 'No assigned teacher'}</p><ClassRoster scheduleId={schedule.id} initialDate={nextClassDay(schedule, merchant?.timezone)} dated={!!schedule.one_off_date} /><ScheduleTemplateEditor key={JSON.stringify(schedule)} schedule={schedule} serviceId={serviceId} staff={staff} onSaved={reload} /></div>{schedule.is_active && <button className="icon-button" aria-label={`Disable session ${displayTime(schedule.start_time)}`} onClick={async () => { try { await api.delete(`/services/${serviceId}/batch-schedules/${schedule.id}`); await reload() } catch (error) { setError(errorMessage(error)) } }}><Trash2 size={16} /> Disable</button>}</div>)}</div></>}</section></div>
}

function ScheduleTemplateEditor({ schedule, serviceId, staff, onSaved }: {
  schedule: BatchSchedule; serviceId: string; staff: Staff[]; onSaved: () => Promise<void>
}) {
  const [error, setError] = useState('')
  const confirm = useConfirm()
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState(false)
  if (schedule.one_off_date) return null
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const studentMove = !!schedule.students && (
      Number(values.get('day')) !== schedule.day_of_week || values.get('teacher') !== (schedule.staff_member_id ?? '')
      || String(values.get('start')).slice(0, 5) !== schedule.start_time.slice(0, 5)
      || String(values.get('end')).slice(0, 5) !== schedule.end_time.slice(0, 5)
    )
    if (studentMove && !(await confirm(schedule.students + ' students are in this batch. They will move with it.')).confirmed) return
    setBusy(true); setError('')
    try {
      await api.patch(`/services/${serviceId}/batch-schedules/${schedule.id}`, {
        day_of_week: Number(values.get('day')), start_time: values.get('start'),
        end_time: values.get('end'), max_capacity: Number(values.get('capacity')),
        staff_member_id: values.get('teacher') || null, is_active: values.has('active'), confirmed_student_move: studentMove,
      })
      await onSaved()
      setOpen(false)
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }
  return <><button className="secondary mt-3" onClick={() => { setError(''); setOpen(true) }}>
    {schedule.is_active ? 'Edit schedule' : 'Edit or reactivate schedule'}</button>
    {open && <Sheet title="Edit schedule" onClose={() => { if (!busy) setOpen(false) }}>
    <p className="mt-2 text-sm">Historical bookings are retained. Upcoming bookings or exceptions require the existing reviewed exception workflow.</p>
    <form onSubmit={save} className="mt-3 grid gap-3 sm:grid-cols-2"><fieldset disabled={busy} className="contents">
      <label>Day<select name="day" defaultValue={schedule.day_of_week}>{days.map((day, index) => <option key={day} value={index}>{day}</option>)}</select></label>
      <label>Starts<TimeInput name="start" required defaultValue={schedule.start_time} /></label>
      <label>Ends<TimeInput name="end" required defaultValue={schedule.end_time} /></label>
      <label>Capacity<input type="number" name="capacity" min={1} required defaultValue={schedule.max_capacity} /></label>
      <label>Teacher<select name="teacher" defaultValue={schedule.staff_member_id ?? ''}><option value="">No assigned teacher</option>{staff.filter(member => member.is_active || member.id === schedule.staff_member_id).map(member => <option key={member.id} value={member.id}>{member.name}</option>)}</select></label>
      <label><input type="checkbox" name="active" defaultChecked={schedule.is_active} /> Active schedule</label>
      <button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save schedule'}</button>
      {error && <p role="alert">{error}</p>}
    </fieldset></form>
    </Sheet>}</>
}

function nextClassDay(schedule: BatchSchedule, timeZone?: string) {
  if (schedule.one_off_date) return schedule.one_off_date
  const today = new Intl.DateTimeFormat('en-CA', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date())
  const date = new Date(today + 'T00:00:00Z')
  date.setUTCDate(date.getUTCDate() + (schedule.day_of_week - date.getUTCDay() + 7) % 7)
  return date.toISOString().slice(0, 10)
}

function WorkshopSheet({ onClose, onSaved }: { onClose: () => void; onSaved: (id: string, day: string) => void }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [requestId] = useState(() => crypto.randomUUID())
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    const values = new FormData(event.currentTarget)
    try { const { data } = await api.post<{id: string; date: string}>('/merchants/me/classes/workshops', {
      request_id: requestId, title: values.get('title'), day: values.get('date'),
      start_time: values.get('start'), end_time: values.get('end'), capacity: Number(values.get('capacity')),
      price: values.get('price'), advance: values.get('advance') || '0',
    }); onSaved(data.id, data.date) } catch (error) { setError(errorMessage(error)) } finally { setBusy(false) }
  }
  return <Sheet title="Add a one-day class" onClose={onClose}><form onSubmit={event => void save(event)} className="grid gap-3 py-3">
    <label>Name<input name="title" required minLength={2} maxLength={160}/></label>
    <label>Date<input name="date" type="date" required/></label>
    <label>Starts<TimeInput name="start" required/></label><label>Ends<TimeInput name="end" required/></label>
    <label>Seats<input name="capacity" type="number" required min={1} max={200}/></label>
    <label>Price<input name="price" type="number" required min={0} step="0.01"/></label>
    <label>Advance (₹0 for pay at visit)<input name="advance" type="number" min={0} step="0.01"/></label>
    {error && <p role="alert">{error}</p>}<button className="primary" disabled={busy}>Save</button>
  </form></Sheet>
}
