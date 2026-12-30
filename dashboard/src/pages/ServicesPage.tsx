import { ManyServices } from '../components/ManyServices'
import { rupees } from '../lib/money'
import { Plus, Trash2, UserPlus } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { Link } from 'react-router-dom'

import { AppointmentSettings } from '../components/AppointmentSettings'
import { ServicePricingEditor } from '../components/ServicePricingEditor'
import { ServicePaymentFields } from '../components/ServicePaymentFields'
import { ServicePhotos } from '../components/PhotoPicker'
import { ServicePolicyEditor } from '../components/ServicePolicyEditor'
import { api, errorCode, errorMessage } from '../lib/api'
import { serviceTypeLabels } from '../lib/booking-labels'
import type { BookingMode, CustomField, PaymentMode, Service, Staff } from '../lib/types'
import { businessWords, isClinic } from '../lib/business-types'
import { useSession } from '../lib/session'
import { useDashboardQuery } from '../lib/useDashboardQuery'

export function ServicesPage() {
  const { merchant } = useSession()
  const serviceQuery = useDashboardQuery<Service[]>('/services')
  const staffQuery = useDashboardQuery<Staff[]>('/staff')
  const services = serviceQuery.data ?? []
  const staff = staffQuery.data ?? []
  const [selected, setSelected] = useState<string[]>([])
  const [mode, setMode] = useState<BookingMode>(businessWords(merchant?.business_vertical).start)
  const [paymentMode, setPaymentMode] = useState<PaymentMode>('NONE')
  const [demo, setDemo] = useState(false)
  const [actionError, setError] = useState('')
  const error = actionError || serviceQuery.error || staffQuery.error
  const [busy, setBusy] = useState(false)
  const [fieldService, setFieldService] = useState('')
  const [fields, setFields] = useState<CustomField[]>([])
  const [blocked, setBlocked] = useState<{ id: string; message: string }>()
  async function removeStaff(id: string) {
    setBlocked(undefined); setError('')
    try { await api.delete(`/staff/${id}`); await load() } catch (failure) {
      if (errorCode(failure) === 'STAFF_HAS_BOOKINGS') setBlocked({ id, message: errorMessage(failure) })
      else setError(errorMessage(failure))
    }
  }
  const load = async () => { serviceQuery.reload(); staffQuery.reload() }

  async function addService(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    const formElement = event.currentTarget; const form = new FormData(formElement)
    const payload: Record<string, unknown> = { title: form.get('title'), category: form.get('category'), description: form.get('description') || null, booking_mode: mode, price: demo ? '0' : form.get('price'), payment_mode: demo ? 'NONE' : paymentMode, advance_token_amount: form.get('advance') || '0', is_free_demo: form.get('is_free_demo') === 'on', staff_member_ids: mode === 'APPOINTMENT' ? selected : [] }
    if (mode === 'APPOINTMENT') payload.duration_minutes = Number(form.get('duration'))
    if (mode === 'BATCH') payload.max_capacity = Number(form.get('capacity'))
    if (mode === 'CUSTOM_ORDER') payload.prep_lead_time_hours = Number(form.get('lead'))
    try { await api.post('/services', payload); formElement.reset(); setPaymentMode('NONE'); setDemo(false); setSelected([]); await load() } catch (requestError) { setError(errorMessage(requestError)) } finally { setBusy(false) }
  }
  async function addStaff(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const formElement = event.currentTarget; const form = new FormData(formElement); await api.post('/staff', { name: form.get('name') }); formElement.reset(); await load() }
  async function selectFields(serviceId: string) { setFieldService(serviceId); setFields((await api.get<CustomField[]>(`/services/${serviceId}/custom-fields`)).data) }
  async function addField(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const formElement = event.currentTarget; const form = new FormData(formElement); const type = String(form.get('field_type')); await api.post(`/services/${fieldService}/custom-fields`, { field_label: form.get('field_label'), field_type: type, options: type === 'DROPDOWN' ? String(form.get('options')).split(',').map((item) => item.trim()).filter(Boolean) : null, is_required: form.get('required') === 'on', display_order: fields.length }); formElement.reset(); await selectFields(fieldService) }

  return <div className="mx-auto max-w-6xl"><h1 className="text-3xl font-bold tracking-tight">Services & staff</h1><p className="mt-2 text-[#68756e]">Add what customers can book and who does it.</p>{(serviceQuery.loading || staffQuery.loading) && <div role="status" aria-label="Loading services" className="panel mt-6 h-16 animate-pulse" />}{error && <p role="alert" className="mt-4 text-red-700">{error}</p>}<div className="mt-8 grid gap-7 xl:grid-cols-[1.1fr_0.9fr]"><section className="panel"><h2>Create a service</h2><form onSubmit={addService} className="mt-5 grid gap-4 sm:grid-cols-2"><label>Title<input required name="title" /></label><label>Category<input required name="category" /></label><label className="sm:col-span-2">Description<textarea name="description" rows={2} /></label><label>Type<select value={mode} onChange={(event) => setMode(event.target.value as BookingMode)}><option value="APPOINTMENT">Appointment</option><option value="BATCH">Class</option></select></label><label>Price<input required name="price" type="text" inputMode="numeric" pattern="[0-9]+" /></label><ServicePaymentFields mode={paymentMode} onChange={setPaymentMode} disabled={demo} /><label className="sm:col-span-2 control-label flex items-start gap-2"><input type="checkbox" name="is_free_demo" checked={demo} onChange={event => setDemo(event.target.checked)} />Free trial class (customers pay nothing)</label><p className="sm:col-span-2 text-sm">The rules for changing a booking are in Settings.</p>{mode === 'APPOINTMENT' && <label>Duration (minutes)<input required name="duration" type="number" min="1" /></label>}{mode === 'BATCH' && <label>Default capacity<input required name="capacity" type="number" min="1" /></label>}{mode === 'CUSTOM_ORDER' && <label>Lead time (hours)<input required name="lead" type="number" min="0" /></label>}{mode === 'APPOINTMENT' && <fieldset className="sm:col-span-2"><legend className="text-sm font-semibold">Who does this service? Leave empty if you do not assign staff.</legend><div className="mt-2 flex flex-wrap gap-2">{staff.filter((member) => member.is_active).map((member) => <label key={member.id} className="chip"><input type="checkbox" checked={selected.includes(member.id)} onChange={(event) => setSelected(event.target.checked ? [...selected, member.id] : selected.filter((id) => id !== member.id))} />{member.name}</label>)}</div></fieldset>}{error && <p className="sm:col-span-2 text-sm text-red-700">{error}</p>}<button disabled={busy} className="primary sm:col-span-2"><Plus size={17} />{busy ? 'Creating…' : 'Create service'}</button></form></section><section className="panel"><h2>Add staff</h2><form onSubmit={addStaff} className="mt-5 flex gap-2"><input required name="name" placeholder="Staff name" /><button className="secondary"><UserPlus size={17} /> Add</button></form>{blocked && <p role="alert" className="mt-4 rounded-xl bg-amber-50 p-3">{blocked.message} <Link className="font-bold underline" to={`/dashboard/bookings?future_staff=${blocked.id}`}>See these bookings</Link></p>}<div className="mt-5 space-y-2">{staff.map((member) => <div key={member.id} className="flex items-center justify-between rounded-xl bg-[#f5f7f5] p-3"><span className={member.is_active ? 'font-semibold' : 'text-[#89938e] line-through'}>{member.name}</span>{member.is_active && <button aria-label={`Disable ${member.name}`} onClick={() => void removeStaff(member.id)} className="icon-button"><Trash2 size={16} /></button>}</div>)}</div></section></div><div className="mt-7"><ManyServices/></div><section className="panel mt-7"><h2>Existing services</h2><div className="mt-5 grid gap-3 md:grid-cols-2">{services.map((service) => <article key={service.id} className="rounded-2xl border border-[#dce4df] p-5"><div className="flex items-start justify-between gap-3"><div><span className="tag">{serviceTypeLabels[service.booking_mode]}</span><h3 className={`mt-3 font-bold ${service.is_active ? '' : 'text-[#89938e] line-through'}`}>{service.title}</h3><p className="mt-1 text-sm text-[#68756e]">{rupees(service.price)} · {service.category}</p></div>{service.is_active && <button className="icon-button" aria-label={`Disable ${service.title}`} onClick={async () => { await api.delete(`/services/${service.id}`); await load() }}><Trash2 size={16} /></button>}</div><ServicePolicyEditor service={service} onSaved={load} /><ServiceDetails key={JSON.stringify(service)} service={service} staff={staff} reload={load} /><ServicePricingEditor service={service} onSaved={load} /><ServicePhotos service={service} onSaved={load} /><AppointmentSettings key={JSON.stringify(service.appointment_options) + String(service.demo_seats_per_session)} service={service} onSaved={load} /><button onClick={() => void selectFields(service.id)} className="mt-4 text-sm font-semibold text-[#176848]">Configure intake fields</button></article>)}</div></section>{fieldService && <section className="panel mt-7"><h2>Custom intake fields</h2><form onSubmit={addField} className="mt-5 grid gap-3 sm:grid-cols-4"><label>Label<input required name="field_label" /></label><label>Type<select name="field_type"><option value="TEXT">Text</option><option value="DROPDOWN">Dropdown</option><option value="BOOLEAN">Yes or no</option></select></label><label>Dropdown options<input name="options" placeholder="Small, Medium" /></label><label className="flex items-end gap-2 pb-3"><input className="size-5" type="checkbox" name="required" /> Required</label><button className="primary sm:col-span-4"><Plus size={17} /> Add field</button></form><div className="mt-4 flex flex-wrap gap-2">{fields.map((field) => <span className="chip" key={field.id}>{field.field_label} · {field.field_type === 'BOOLEAN' ? 'Yes or no' : field.field_type === 'FILE_UPLOAD' ? 'Legacy field' : field.field_type.toLowerCase()}{field.is_required ? ' *' : ''}<button onClick={async () => { await api.delete(`/services/${fieldService}/custom-fields/${field.id}`); await selectFields(fieldService) }}><Trash2 size={14} /></button></span>)}</div></section>}</div>
}

function ServiceDetails({ service, staff, reload }: { service: Service; staff: Staff[]; reload: () => Promise<void> }) {
  const { merchant } = useSession()
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    setBusy(true)
    try {
      await api.patch(`/services/${service.id}`, {
        title: values.get('title'), category: values.get('category'), description: values.get('description') || null,
        ...(service.booking_mode === 'APPOINTMENT' ? { duration_minutes: Number(values.get('duration')), staff_member_ids: values.getAll('staff') } : {}),
        repeat_after_days: values.get('repeat') ? Number(values.get('repeat')) * Number(values.get('repeat_unit')) : null,
        before_visit_note: values.get('before_visit_note') || null,
        is_active: values.has('active'),
      })
      setMessage('Saved'); await reload()
    } catch (error) { setMessage(errorMessage(error)) }
    finally { setBusy(false) }
  }
  return <details className="mt-4"><summary>Edit service details</summary>
    <form onSubmit={submit} className="mt-3 grid gap-3">
      <p>Existing bookings keep their original details and price. Changes apply to new bookings.</p>
      <label>Name<input required name="title" minLength={2} maxLength={160} defaultValue={service.title}/></label>
      <label>Category<input required name="category" defaultValue={service.category}/></label>
      <label>Description<textarea name="description" defaultValue={service.description ?? ''}/></label>
      {service.booking_mode === 'APPOINTMENT' && <><label>Duration (minutes)<input name="duration" type="number" required min={1} defaultValue={service.duration_minutes ?? 30}/></label>
      {staff.filter(s => s.is_active).map(s => <label key={s.id}><input type="checkbox" name="staff" value={s.id} defaultChecked={service.staff_member_ids.includes(s.id)} /> {s.name}</label>)}</>}
      <fieldset className="grid grid-cols-2 gap-2"><legend>Usually comes back after</legend>
        <input aria-label="Repeat interval" name="repeat" type="number" min={1} max={730} defaultValue={service.repeat_after_days ?? ''}/>
        <select aria-label="Repeat interval unit" name="repeat_unit"><option value="1">Days</option><option value="7">Weeks</option></select>
      </fieldset>
      <label>Note before the visit<textarea name="before_visit_note" rows={2} maxLength={300}
        defaultValue={service.before_visit_note ?? ''}/></label>
      {isClinic(merchant?.business_vertical) &&
        <p>Do not name a treatment. This note is sent on WhatsApp.</p>}
      <label><input name="active" type="checkbox" defaultChecked={service.is_active}/> Accept new bookings</label>
      <button disabled={busy} className="secondary">Save service details</button>{message && <p role="status">{message}</p>}
    </form></details>
}
