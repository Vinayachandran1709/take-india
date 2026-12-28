import { displayDate, displayTime } from '../lib/time'
import { TimeInput } from './TimeInput'
import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { useSession } from '../lib/session'
import { api, errorMessage } from '../lib/api'
import type { BatchSchedule, Service, Staff } from '../lib/types'

type Kind = 'CANCEL_SESSION' | 'CHANGE_SESSION' | 'EXTRA_SESSION' | 'BLOCK_DAY' | 'STAFF_OFF' | 'BLOCK_HOURS'
type Draft = { kind: Kind; booking_date: string; service_id: string | null; batch_schedule_id: string | null;
  staff_member_id: string | null; new_staff_member_id: string | null; replace_teacher: boolean;
  start_time: string | null; end_time: string | null; max_capacity: number | null; reason: string | null }
type Item = { id: string; is_active: boolean; draft: Draft }
type Operation = { request_id: string; action: 'create' | 'replace' | 'remove'; target_id: string | null; draft: Draft | null }
type Preview = { students?: number; keep_bookings: boolean; operation: Operation; change: Draft; preview_hash: string; affected: { id: string; reference: string;
  service: string; date: string; time: string; advance_status: string }[] }
const labels: Record<Kind,string> = {BLOCK_DAY:'Close a day', STAFF_OFF:'Time off for one person', BLOCK_HOURS:'Close a few hours', CHANGE_SESSION:'Change class', EXTRA_SESSION:'Extra class', CANCEL_SESSION:'Cancel class'}
const paymentLabels: Record<string,string> = {
  AWAITING: 'Payment waiting', CLAIMED: 'Payment to check', RECEIVED: 'Received',
  NOT_RECEIVED: 'Payment not found', PAY_AT_VENUE: 'Pay at visit', NO_ADVANCE: 'No advance',
}
const empty: Draft = { kind: 'BLOCK_DAY', booking_date: '', service_id: null, batch_schedule_id: null,
  staff_member_id: null, new_staff_member_id: null, replace_teacher: false, start_time: null,
  end_time: null, max_capacity: null, reason: null }

export function ScheduleExceptions({ closuresOnly = false }: { closuresOnly?: boolean }) {
  const { merchant } = useSession()
  const dateKey = new Intl.DateTimeFormat('en-CA', {
    timeZone: merchant?.timezone, year: 'numeric', month: '2-digit', day: '2-digit',
  }).format()
  const tomorrowDate = new Date(dateKey + 'T00:00:00Z')
  tomorrowDate.setUTCDate(tomorrowDate.getUTCDate() + 1)
  const tomorrow = tomorrowDate.toISOString().slice(0, 10)
  const closureKinds = ['BLOCK_HOURS', 'BLOCK_DAY', 'STAFF_OFF']
  const kindOptions = closuresOnly ? closureKinds : [...closureKinds, 'CANCEL_SESSION', 'CHANGE_SESSION', 'EXTRA_SESSION']

  const [services, setServices] = useState<Service[]>([])
  const [staff, setStaff] = useState<Staff[]>([])
  const [items, setItems] = useState<Item[]>([])
  const [schedules, setSchedules] = useState<{ serviceId: string; items: BatchSchedule[] }>({ serviceId: '', items: [] })
  const [draft, setDraft] = useState<Draft>(closuresOnly ? { ...empty, kind: 'BLOCK_HOURS', booking_date: dateKey } : empty)
  const [target, setTarget] = useState('')
  const [preview, setPreview] = useState<Preview | null>(null)
  const [attested, setAttested] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [groupUpdate, setGroupUpdate] = useState<{id: string; kind: Kind}>()
  const [groupText, setGroupText] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    Promise.all([api.get<Service[]>(merchant?.settings_pin_set ? '/merchants/me/quick-services' : '/services', { signal: controller.signal }),
      api.get<Staff[]>(merchant?.settings_pin_set ? '/merchants/me/quick-staff' : '/staff', { signal: controller.signal }),
      api.get<Item[]>('/merchants/me/schedule-exceptions', { signal: controller.signal })]).then(([services, staff, exceptions]) => {
      if (!controller.signal.aborted) { setServices(services.data.filter((item) => item.booking_mode === 'BATCH' && item.is_active)); setStaff(staff.data.filter((item) => item.is_active)); setItems(exceptions.data) }
    }).catch((error) => { if (!controller.signal.aborted) setError(errorMessage(error)) })
    return () => controller.abort()
  }, [merchant?.settings_pin_set])
  useEffect(() => {
    if (!draft.service_id) return
    const serviceId = draft.service_id
    const controller = new AbortController()
    api.get<BatchSchedule[]>(merchant?.settings_pin_set ? `/merchants/me/quick-services/${serviceId}/batches` : `/services/${serviceId}/batch-schedules`, { signal: controller.signal }).then(({ data }) => {
      if (!controller.signal.aborted) setSchedules({ serviceId, items: data.filter((item) => item.is_active) })
    }).catch((error) => { if (!controller.signal.aborted) setError(errorMessage(error)) })
    return () => controller.abort()
  }, [draft.service_id, merchant?.settings_pin_set])

  function change(values: Partial<Draft>) { setDraft({ ...draft, ...values }); setPreview(null); setAttested(false); setError(''); setMessage('') }
  async function requestPreview(operation: Operation) {
    setBusy(true); setPreview(null); setAttested(false); setError(''); setMessage('')
    try { setPreview((await api.post<Preview>('/merchants/me/schedule-exceptions/preview', operation)).data) }
    catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }
  function submit(event: FormEvent) {
    event.preventDefault()
    void requestPreview({ request_id: crypto.randomUUID(), action: target ? 'replace' : 'create', target_id: target || null, draft })
  }
  async function confirm() {
    if (!preview || !attested || busy) return
    setBusy(true); setError(''); setGroupUpdate(undefined); setGroupText('')
    try {
      const { data } = await api.post<{ cancelled?: number; idempotent: boolean; exception?: { id: string } }>('/merchants/me/schedule-exceptions/confirm', { operation: preview.operation, preview_hash: preview.preview_hash, confirm_cancellations: true })
      setMessage(preview.keep_bookings ? 'Saved. Existing bookings were kept.' : data.idempotent ? 'This exact action was already saved.' : `Saved. ${data.cancelled ?? 0} booking(s) cancelled; notification attempts follow consent. Customers rebook normally.`)
      if (data.exception && preview.operation.action !== 'remove'
        && ['CHANGE_SESSION','CANCEL_SESSION','BLOCK_DAY','BLOCK_HOURS'].includes(preview.change.kind)) {
        setGroupUpdate({id: data.exception.id, kind: preview.change.kind})
      }
      setItems((await api.get<Item[]>('/merchants/me/schedule-exceptions')).data)
      setPreview(null); setAttested(false); setTarget(''); setDraft(empty)
    } catch (error) { setError(errorMessage(error)); setPreview(null); setAttested(false) }
    finally { setBusy(false) }
  }
  async function copyGroupUpdate() {
    if (!groupUpdate || busy) return
    setBusy(true); setError('')
    try {
      const {data} = await api.get<{text: string}>('/merchants/me/share/group', {params: {
        kind: groupUpdate.kind, exception_id: groupUpdate.id,
      }})
      setGroupText(data.text)
      try { await navigator.clipboard.writeText(data.text); setMessage('Group update copied.') }
      catch { setMessage('Select the group update below to copy it.') }
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }
  const sessionKind = ['CANCEL_SESSION', 'CHANGE_SESSION'].includes(draft.kind)
  const timed = ['STAFF_OFF', 'CHANGE_SESSION', 'EXTRA_SESSION', 'BLOCK_HOURS'].includes(draft.kind)
  const visibleItems = closuresOnly ? items.filter(item => closureKinds.includes(item.draft.kind)) : items
  return <section className="panel mt-7"><h2>{closuresOnly ? 'Closed times' : 'Change one date'}</h2>
    <p className="mt-3 text-sm">Existing bookings are shown before you save.</p>
    <p className="mt-2 text-sm">Leave a time, seat count or teacher unchanged to keep it as it is.</p>
    <form onSubmit={submit} className="mt-5"><fieldset disabled={busy} className="grid gap-4 sm:grid-cols-2">
      <label>Exception type<select aria-label="Exception type" value={draft.kind} onChange={(event) => { setDraft({ ...empty, kind: event.target.value as Kind, booking_date: draft.booking_date }); setPreview(null); setAttested(false) }}>{kindOptions.map((kind) => <option key={kind} value={kind}>{labels[kind as Kind]}</option>)}</select></label>
      {closuresOnly && <div className="flex gap-2">
        <button type="button" className="secondary" onClick={() => change({ booking_date: dateKey })}>Today</button>
        <button type="button" className="secondary" onClick={() => change({ booking_date: tomorrow })}>Tomorrow</button>
      </div>}
      <label>Exception date<input required type="date" value={draft.booking_date} onChange={(event) => change({ booking_date: event.target.value })} /></label>
      {(sessionKind || draft.kind === 'EXTRA_SESSION') && <label>Class service<select aria-label="Class service" required value={draft.service_id ?? ''} onChange={(event) => change({ service_id: event.target.value || null, batch_schedule_id: null })}><option value="">Choose a class service</option>{services.map((service) => <option key={service.id} value={service.id}>{service.title}</option>)}</select></label>}
      {sessionKind && <label>Class session<select aria-label="Class session" required value={draft.batch_schedule_id ?? ''} onChange={(event) => change({ batch_schedule_id: event.target.value || null })}><option value="">Choose a session</option>{schedules.serviceId === draft.service_id && schedules.items.map((session) => <option key={session.id} value={session.id}>{session.one_off_date ? displayDate(session.one_off_date, merchant?.timezone) : ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][session.day_of_week]} · {displayTime(session.start_time)}–{displayTime(session.end_time)}</option>)}</select></label>}
      {draft.kind === 'STAFF_OFF' && <label>Staff off<select aria-label="Staff off" required value={draft.staff_member_id ?? ''} onChange={(event) => change({ staff_member_id: event.target.value || null })}><option value="">Choose staff</option>{staff.map((member) => <option key={member.id} value={member.id}>{member.name}</option>)}</select></label>}
      {draft.kind === 'BLOCK_HOURS' && <p>Classes in these hours continue. To stop a class, cancel that class.</p>}
      {timed && <><label>Exception starts{!['EXTRA_SESSION','BLOCK_HOURS'].includes(draft.kind) && ' (optional)'}<TimeInput aria-label="Exception starts" required={['EXTRA_SESSION','BLOCK_HOURS'].includes(draft.kind)} value={draft.start_time?.slice(0, 5) ?? ''} onChange={(event) => change({ start_time: event.target.value || null })} /></label><label>Exception ends<TimeInput aria-label="Exception ends" required={['EXTRA_SESSION','BLOCK_HOURS'].includes(draft.kind)} value={draft.end_time?.slice(0, 5) ?? ''} onChange={(event) => change({ end_time: event.target.value || null })} /></label></>}
      {['CHANGE_SESSION', 'EXTRA_SESSION'].includes(draft.kind) && <><label>New capacity<input type="number" min="1" required={draft.kind === 'EXTRA_SESSION'} value={draft.max_capacity ?? ''} onChange={(event) => change({ max_capacity: event.target.value ? Number(event.target.value) : null })} /></label>
        {draft.kind === 'CHANGE_SESSION' && <label className="flex items-center gap-2"><input type="checkbox" checked={draft.replace_teacher} onChange={(event) => change({ replace_teacher: event.target.checked, new_staff_member_id: null })} />Change teacher</label>}
        {(draft.kind === 'EXTRA_SESSION' || draft.replace_teacher) && <label>New teacher<select aria-label="New teacher" value={draft.new_staff_member_id ?? ''} onChange={(event) => change({ new_staff_member_id: event.target.value || null })}><option value="">No assigned teacher</option>{staff.map((member) => <option key={member.id} value={member.id}>{member.name}</option>)}</select></label>}</>}
      <label className="sm:col-span-2">Reason (optional)<input maxLength={300} value={draft.reason ?? ''} onChange={(event) => change({ reason: event.target.value || null })} /></label>
      <button className="primary">{busy ? 'Checking…' : target ? 'Preview edited exception' : 'Preview exception'}</button>
      {target && <button type="button" className="secondary" onClick={() => { setTarget(''); setDraft(empty); setPreview(null); setAttested(false) }}>Stop editing</button>}
    </fieldset></form>
    {preview && <section className="mt-5 rounded-xl border border-[#dce4df] p-4"><p className="mb-3 font-semibold">{preview.operation.action === 'remove' ? 'Remove' : 'Save'}: {labels[preview.change.kind]} · {displayDate(preview.change.booking_date)}{preview.change.start_time ? ` · ${displayTime(preview.change.start_time)}–${displayTime(preview.change.end_time ?? "")}` : ''}{preview.change.max_capacity ? ` · capacity ${preview.change.max_capacity}` : ''}{preview.change.replace_teacher ? ` · teacher: ${staff.find((member) => member.id === preview.change.new_staff_member_id)?.name ?? 'none assigned'}` : ''}</p>{!!preview.students && <p>{preview.students} students in this class.</p>}<h3 className="font-bold">{preview.change.kind === 'BLOCK_HOURS' ? (preview.affected.length === 1 ? 'This visit is still booked.' : 'These ' + preview.affected.length + ' visits are still booked.') : preview.affected.length + ' affected booking(s) will be ' + (preview.keep_bookings ? 'kept' : 'cancelled')}</h3>{!preview.keep_bookings && <p className="mt-2 text-sm">Check which payments arrived before returning money. Existing bookings won’t be moved or restored.</p>}<ul className="mt-3 space-y-2">{preview.affected.map((item) => <li key={item.id}>{item.reference} · {item.service} · {displayDate(item.date)} {displayTime(item.time)} · {paymentLabels[item.advance_status] ?? 'Check booking for payment'}
      {preview.change.kind === 'BLOCK_HOURS' && <Link className="ml-2 underline" to={'/dashboard/bookings/' + item.id}>Move or cancel</Link>}</li>)}</ul><label className="mt-4 flex items-start gap-2"><input type="checkbox" checked={attested} onChange={(event) => setAttested(event.target.checked)} disabled={busy} />I reviewed the impact on bookings and approve this exact schedule change.</label><button className="primary mt-4 w-full sm:w-auto" disabled={!attested || busy} onClick={() => void confirm()}>{busy ? 'Saving…' : 'Confirm reviewed change'}</button></section>}
    {error && <p role="alert" className="mt-4 text-red-700">{error}</p>}{message && <p role="status" className="mt-4">{message}</p>}
    {groupUpdate && <button type="button" className="secondary mt-3" disabled={busy}
      onClick={() => void copyGroupUpdate()}>Copy update for your group</button>}
    {groupText && <label className="mt-2 block">Group update<textarea readOnly rows={3}
      value={groupText} onFocus={event => event.target.select()}/></label>}
    <h3 className="mt-6 font-bold">Active upcoming exceptions</h3>{visibleItems.length === 0 && <p className="mt-2 text-sm">No active upcoming exceptions.</p>}
    <ul className="mt-3 space-y-3">{visibleItems.map((item) => <li key={item.id} className="rounded-xl bg-[#f4f7f5] p-3"><p>{displayDate(item.draft.booking_date)} · {labels[item.draft.kind]}</p>{item.draft.reason && <p className="mt-1 text-sm">{item.draft.reason}</p>}<div className="mt-3 flex gap-2"><button className="secondary" disabled={busy} onClick={() => { setTarget(item.id); setDraft(item.draft); setPreview(null); setAttested(false); setError('') }}>Edit</button><button className="secondary" disabled={busy} onClick={() => void requestPreview({ request_id: crypto.randomUUID(), action: 'remove', target_id: item.id, draft: null })}>Preview removal</button></div></li>)}</ul>
  </section>
}
