import { PrivateLink } from '../components/PrivateLink'
import { useEffect, useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import type { CustomField, Service } from '../lib/types'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import { useSession } from '../lib/session'

type Slot = { start_time: string; end_time: string; available: boolean; batch_schedule_id?: string;
  remaining_capacity?: number; available_staff?: { id: string; name: string }[] }
export function ManualBooking({ onDone }: { onDone: () => void }) {
  const { merchant } = useSession()
  const slug = merchant?.slug ?? ''
  const serviceQuery = useDashboardQuery<Service[]>('/services')
  const options = serviceQuery.data && merchant ? { services: serviceQuery.data.filter(item => item.is_active), slug: merchant.slug } : null
  const [serviceId, setService] = useState('')
  const [date, setDate] = useState('')
  const [selected, setSelected] = useState('')
  const [fields, setFields] = useState<CustomField[]>([])
  const [custom, setCustom] = useState<Record<string, string | boolean>>({})
  const [slots, setSlots] = useState<{ key: string; items: Slot[] }>({ key: '', items: [] })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [pending, setPending] = useState<{id:string; phone:string; consent:boolean}>()
  const [message, setMessage] = useState('')
  const key = JSON.stringify([serviceId, date])
  const service = options?.services.find((item) => item.id === serviceId)
  const ready = slots.key === key
  const chosen = ready ? slots.items.find((item) => `${item.start_time}:${item.batch_schedule_id ?? ''}` === selected) : undefined

  useEffect(() => {
    if (!serviceId || !date || !slug) return
    const controller = new AbortController()
    Promise.all([api.get<{ available_slots: Slot[] }>(`/storefront/${encodeURIComponent(slug)}/available-slots`,
      { params: { service_id: serviceId, date }, signal: controller.signal }),
    api.get<CustomField[]>(`/services/${serviceId}/custom-fields`, { signal: controller.signal })]).then(([availability, intake]) => {
      if (!controller.signal.aborted) { setSlots({ key, items: availability.data.available_slots.filter((item) => item.available) }); setFields(intake.data) }
    }).catch((error) => { if (!controller.signal.aborted) setError(errorMessage(error)) })
    return () => controller.abort()
  }, [serviceId, date, key, slug])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !service || !ready || !chosen) return
    const form = event.currentTarget
    const values = new FormData(form)
    const payload: Record<string, unknown> = { service_id: service.id, booking_date: date,
      customer_note: values.get('note') || null, customer_name: values.get('name'), customer_phone: values.get('phone'),
      whatsapp_consent: values.get('consent') === 'on', custom_field_responses: custom }
    if (service.booking_mode === 'BATCH') payload.batch_schedule_id = chosen.batch_schedule_id
    else {
      payload.start_time = service.booking_mode === 'CUSTOM_ORDER' ? values.get('start') : chosen.start_time
      if (service.booking_mode === 'CUSTOM_ORDER') payload.end_time = values.get('end')
      else if (values.get('staff')) payload.staff_member_id = values.get('staff')
    }
    setBusy(true); setError(''); setMessage(''); setPending(undefined)
    try {
      const { data } = await api.post<{ owner_booking_id: string; booking_reference: string; booking_status: string }>('/bookings/manual', payload)
      if (data.booking_status === 'PENDING_PAYMENT') setPending({id:data.owner_booking_id,phone:String(values.get('phone')),consent:values.has('consent')})
      setMessage(`${data.booking_reference}: ${data.booking_status === 'CONFIRMED' ? 'confirmed' : 'Pending payment (30 minutes) — mark received only after checking the actual payment'}.`)
      setService(''); setDate(''); setSelected(''); setCustom({}); form.reset(); onDone()
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }
  return <section className="panel mt-6"><h2>Add a booking</h2><p className="mt-2 text-sm">Availability and demo rules still apply. Owners may override the public three-booking limit; direct advances require payment review.</p>
    <form onSubmit={submit} className="mt-4 grid gap-4 sm:grid-cols-2">
      <label>Service<select aria-label="Service" required value={serviceId} onChange={(event) => { setService(event.target.value); setSelected(''); setCustom({}); setError('') }}><option value="">Choose a service</option>{options?.services.map((item) => <option value={item.id} key={item.id}>{item.title}{item.is_free_demo ? ' · Free demo' : ''}</option>)}</select></label>
      <label>Date<input required type="date" value={date} onChange={(event) => { setDate(event.target.value); setSelected(''); setError('') }} /></label>
      {serviceId && date && !ready && <p role="status">Loading available times…</p>}
      {ready && <label>Available time<select aria-label="Available time" required value={selected} onChange={(event) => setSelected(event.target.value)}><option value="">Choose a time</option>{slots.items.map((slot) => <option key={`${slot.start_time}:${slot.batch_schedule_id ?? ''}`} value={`${slot.start_time}:${slot.batch_schedule_id ?? ''}`}>{slot.start_time.slice(0, 5)}–{slot.end_time.slice(0, 5)}{slot.remaining_capacity != null ? ` · ${slot.remaining_capacity} seats` : ''}</option>)}</select></label>}
      {chosen?.available_staff && <label>Staff<select name="staff"><option value="">Any available</option>{chosen.available_staff.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
      {service?.booking_mode === 'CUSTOM_ORDER' && chosen && <><label>From<input required type="time" name="start" min={chosen.start_time} max={chosen.end_time} /></label><label>Until<input required type="time" name="end" min={chosen.start_time} max={chosen.end_time} /></label></>}
      <label>Customer name<input required name="name" minLength={2} maxLength={160} /></label>
      <label>Customer phone<input required name="phone" type="tel" /></label>
      <label>Customer note (optional)<textarea name="note" maxLength={500}/></label>
      {ready && fields.map((field) => field.field_type === 'FILE_UPLOAD' ? null : field.field_type === 'BOOLEAN' ? <label className="flex items-center gap-2" key={field.id}><input type="checkbox" checked={Boolean(custom[field.field_label])} onChange={(event) => setCustom({ ...custom, [field.field_label]: event.target.checked })} />{field.field_label}</label> : <label key={field.id}>{field.field_label}{field.is_required ? ' *' : ''}{field.field_type === 'DROPDOWN' ? <select required={field.is_required} value={String(custom[field.field_label] ?? '')} onChange={(event) => setCustom({ ...custom, [field.field_label]: event.target.value })}><option value="">Choose</option>{field.options?.map((option) => <option key={option}>{option}</option>)}</select> : <input required={field.is_required} value={String(custom[field.field_label] ?? '')} onChange={(event) => setCustom({ ...custom, [field.field_label]: event.target.value })} />}</label>)}
      <label className="sm:col-span-2 flex items-start gap-2"><input type="checkbox" name="consent" />The customer agreed to WhatsApp updates about this booking. Send their confirmation if available.</label>
      <button className="primary" disabled={busy || !ready || !chosen}>{busy ? 'Saving…' : 'Add booking'}</button>
    </form>{pending && <PrivateLink {...pending} pending />}{error && <p role="alert" className="mt-3 text-red-700">{error}</p>}{message && <p role="status" className="mt-3">{message}</p>}
  </section>
}
