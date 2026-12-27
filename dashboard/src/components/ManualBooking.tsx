import { displayTime } from '../lib/time'
import { TimeInput } from './TimeInput'
import { MessageSheet } from './MessageSheet'
import { PrivateLink } from '../components/PrivateLink'
import { useEffect, useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import { useOnline } from '../lib/connection'
import type { CustomField, Service } from '../lib/types'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import { useSession } from '../lib/session'
import { rupees } from '../lib/money'

type Slot = { start_time: string; end_time: string; available: boolean; batch_schedule_id?: string;
  remaining_capacity?: number; available_staff?: { id: string; name: string }[]; demo_seats_remaining?: number }
type Quote = { total_price: string; advance: string; duration_minutes: number }
export function ManualBooking({ onDone }: { onDone: () => void }) {
  const { merchant } = useSession()
  const online = useOnline()
  const slug = merchant?.slug ?? ''
  const serviceQuery = useDashboardQuery<Service[]>(merchant?.settings_pin_set ? '/merchants/me/quick-services' : '/services')
  const options = serviceQuery.data && merchant ? { services: serviceQuery.data.filter(item => item.is_active), slug: merchant.slug } : null
  const [serviceId, setService] = useState('')
  const [date, setDate] = useState('')
  const [variant, setVariant] = useState('')
  const [extras, setExtras] = useState<string[]>([])
  const [addons, setAddons] = useState<string[]>([])
  const [useDemo, setUseDemo] = useState(false)
  const [selected, setSelected] = useState('')
  const [fields, setFields] = useState<CustomField[]>([])
  const [custom, setCustom] = useState<Record<string, string | boolean>>({})
  const [slots, setSlots] = useState<{ key: string; items: Slot[]; quote?: Quote }>({ key: '', items: [] })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [pending, setPending] = useState<string>()
  const [draft, setDraft] = useState<{id: string; name: string; kind: 'CONFIRMED' | 'PAYMENT_LINK'}>()
  const [showDraft, setShowDraft] = useState(false)
  const [message, setMessage] = useState('')
  const key = JSON.stringify([serviceId, date, variant, extras, addons])
  const service = options?.services.find((item) => item.id === serviceId)
  const ready = slots.key === key
  const available = slots.items.filter(item => !useDemo || item.demo_seats_remaining)
  const chosen = ready ? available.find((item) => `${item.start_time}:${item.batch_schedule_id ?? ''}` === selected) : undefined
  const serviceOptions = service?.appointment_options
  const toggle = (values: string[], id: string) =>
    values.includes(id) ? values.filter(item => item !== id) : [...values, id]
  function selectService(id: string) {
    setService(id); setSelected(''); setCustom({}); setError('')
    setVariant(''); setExtras([]); setAddons([]); setUseDemo(false)
  }

  useEffect(() => {
    if (!serviceId || !date || !slug) return
    const controller = new AbortController()
    Promise.all([api.get<{ available_slots: Slot[]; appointment_total: Quote }>('/merchants/me/available-slots',
      { params: { service_id: serviceId, date, variant_id: variant || null, additional_service_ids: extras, add_on_ids: addons },
        paramsSerializer: { indexes: null }, signal: controller.signal }),
    api.get<CustomField[]>(merchant?.settings_pin_set ? `/merchants/me/quick-services/${serviceId}/questions` : `/services/${serviceId}/custom-fields`, { signal: controller.signal })]).then(([availability, intake]) => {
      if (!controller.signal.aborted) { setSlots({ key, items: availability.data.available_slots.filter((item) => item.available), quote: availability.data.appointment_total }); setFields(intake.data) }
    }).catch((error) => { if (!controller.signal.aborted) setError(errorMessage(error)) })
    return () => controller.abort()
  }, [serviceId, date, key, slug, variant, extras, addons, merchant?.settings_pin_set])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !online || !service || !ready || !chosen) return
    const form = event.currentTarget
    const values = new FormData(form)
    const payload: Record<string, unknown> = { service_id: service.id, booking_date: date,
      customer_note: values.get('note') || null, customer_name: values.get('name'), customer_phone: values.get('phone'),
      whatsapp_consent: values.get('consent') === 'on', custom_field_responses: custom }
    if (slots.quote) {
      payload.appointment = { variant_id: variant || null, additional_service_ids: extras, add_on_ids: addons }
      payload.expected_appointment = slots.quote
    }
    if (service.booking_mode === 'BATCH') {
      payload.batch_schedule_id = chosen.batch_schedule_id
      if (useDemo) payload.use_demo_seat = true
    }
    else {
      payload.start_time = service.booking_mode === 'CUSTOM_ORDER' ? values.get('start') : chosen.start_time
      if (service.booking_mode === 'CUSTOM_ORDER') payload.end_time = values.get('end')
      else if (values.get('staff')) payload.staff_member_id = values.get('staff')
    }
    setBusy(true); setError(''); setMessage(''); setPending(undefined)
    try {
      const { data } = await api.post<{ owner_booking_id: string; booking_reference: string; booking_status: string }>('/bookings/manual', payload)
      setPending(data.booking_status === 'PENDING_PAYMENT' ? data.owner_booking_id : undefined)
      setShowDraft(false)
      setDraft(values.has('consent') ? {
        id: data.owner_booking_id, name: String(values.get('name')),
        kind: data.booking_status === 'CONFIRMED' ? 'CONFIRMED' : 'PAYMENT_LINK',
      } : undefined)
      setMessage(data.booking_reference + (data.booking_status === 'CONFIRMED'
        ? ': confirmed.'
        : ': time held for 30 minutes. Send the payment link, then check your bank before you accept the payment.'))
      selectService(''); setDate(''); form.reset(); onDone()
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }
  return <section className="panel mt-6"><h2>Add a booking</h2><p className="mt-2 text-sm">Choose a free time. If payment is needed now, the time is held for 30 minutes.</p>
    <form onSubmit={submit} className="mt-4 grid gap-4 sm:grid-cols-2">
      <label>Service<select aria-label="Service" required value={serviceId} onChange={(event) => selectService(event.target.value)}><option value="">Choose a service</option>{options?.services.map((item) => <option value={item.id} key={item.id}>{item.title}{item.is_free_demo ? ' · Free demo' : ''}</option>)}</select></label>
      <label>Date<input required type="date" value={date} onChange={(event) => { setDate(event.target.value); setSelected(''); setError('') }} /></label>
      {Boolean(service?.demo_seats_per_session) && <label><input type="checkbox" checked={useDemo} onChange={event => { setUseDemo(event.target.checked); setSelected('') }} /> Use a free trial seat</label>}
      {serviceOptions && <fieldset className="sm:col-span-2 space-y-2">
        <legend>Appointment options</legend>
        {!!serviceOptions.variants.length && <label>Variant<select value={variant} onChange={event => { setVariant(event.target.value); setSelected(''); setError('') }}>
          <option value="">Standard</option>
          {serviceOptions.variants.map(item => <option value={item.id} key={item.id}>{item.label} · {rupees(item.price)}</option>)}
        </select></label>}
        {serviceOptions.add_ons.map(item => {
          const active = addons.includes(item.id)
          const group = item.exclusive_group?.toLowerCase()
          const incompatible = serviceOptions.add_ons.some(other => group && addons.includes(other.id) && other.id !== item.id && other.exclusive_group?.toLowerCase() === group)
          return <label key={item.id}><input type="checkbox" checked={active} disabled={!active && (addons.length >= 3 || incompatible)} onChange={() => {
            setAddons(toggle(addons, item.id)); setSelected(''); setError('')
          }} />{item.label} · +{rupees(item.price)}</label>
        })}
        {serviceOptions.allow_combination && options?.services.filter(item => item.id !== serviceId &&
          item.appointment_options?.allow_combination && !item.appointment_options.variants.length && !item.appointment_options.add_ons.length,
        ).map(item => <label key={item.id}><input type="checkbox" checked={extras.includes(item.id)}
          disabled={extras.length >= 3 && !extras.includes(item.id)} onChange={() => {
            setExtras(toggle(extras, item.id)); setSelected(''); setError('')
          }} />{item.title}</label>)}
        {ready && slots.quote && <p>{rupees(slots.quote.total_price)} · {slots.quote.duration_minutes} min</p>}
      </fieldset>}
      {serviceId && date && !ready && <p role="status">Loading available times…</p>}
      {ready && <label>Available time<select aria-label="Available time" required value={selected} onChange={(event) => setSelected(event.target.value)}><option value="">Choose a time</option>{available.map((slot) => <option key={`${slot.start_time}:${slot.batch_schedule_id ?? ''}`} value={`${slot.start_time}:${slot.batch_schedule_id ?? ''}`}>{displayTime(slot.start_time)}–{displayTime(slot.end_time)}{slot.remaining_capacity != null ? ` · ${slot.remaining_capacity} seats` : ''}</option>)}</select></label>}
      {chosen?.available_staff && <label>Staff<select name="staff"><option value="">Any available</option>{chosen.available_staff.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>}
      {service?.booking_mode === 'CUSTOM_ORDER' && chosen && <><label>From<TimeInput required name="start" min={chosen.start_time} max={chosen.end_time} /></label><label>Until<TimeInput required name="end" min={chosen.start_time} max={chosen.end_time} /></label></>}
      <label>Customer name<input required name="name" minLength={2} maxLength={160} /></label>
      <label>Customer phone<input required name="phone" type="tel" /></label>
      <label>Customer note (optional)<textarea name="note" maxLength={500}/></label>
      {ready && fields.map((field) => field.field_type === 'FILE_UPLOAD' ? null : field.field_type === 'BOOLEAN' ? <label className="flex items-center gap-2" key={field.id}><input type="checkbox" checked={Boolean(custom[field.field_label])} onChange={(event) => setCustom({ ...custom, [field.field_label]: event.target.checked })} />{field.field_label}</label> : <label key={field.id}>{field.field_label}{field.is_required ? ' *' : ''}{field.field_type === 'DROPDOWN' ? <select required={field.is_required} value={String(custom[field.field_label] ?? '')} onChange={(event) => setCustom({ ...custom, [field.field_label]: event.target.value })}><option value="">Choose</option>{field.options?.map((option) => <option key={option}>{option}</option>)}</select> : <input required={field.is_required} value={String(custom[field.field_label] ?? '')} onChange={(event) => setCustom({ ...custom, [field.field_label]: event.target.value })} />}</label>)}
      <label className="sm:col-span-2 control-label flex items-start gap-2"><input type="checkbox" name="consent" />The customer agreed that we can message them on WhatsApp about this booking.</label>
      <button className="primary" disabled={busy || !online || !ready || !chosen}>{busy ? 'Saving…' : 'Add booking'}</button>
    </form>{pending && <PrivateLink id={pending} />}
    {draft && <button className="secondary mt-3 min-h-11" onClick={() => setShowDraft(true)}>
      {draft.kind === 'CONFIRMED' ? 'Send confirmation on WhatsApp' : 'Send payment link'}
    </button>}
    {draft && showDraft && <MessageSheet {...draft} onClose={() => setShowDraft(false)}
      onTaskChanged={onDone} />}{error && <p role="alert" className="mt-3 text-red-700">{error}</p>}{message && <p role="status" className="mt-3">{message}</p>}
  </section>
}
