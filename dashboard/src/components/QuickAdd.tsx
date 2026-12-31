import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { api, errorMessage } from '../lib/api'
import { useOnline } from '../lib/connection'
import { invalidateDashboardQueries } from '../lib/dashboard-cache'
import type { QuickAddSeed } from '../lib/quick-add'
import { useSession } from '../lib/session'
import { displayDate, displayTime, whenText } from '../lib/time'
import type { CustomField, Service } from '../lib/types'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import { GivePlanSheet } from './GivePlanSheet'
import { MessageSheet } from './MessageSheet'
import { TimeInput } from './TimeInput'

type Client = { id: string; name: string; last_four: string; last_visit: string | null; last_service_id: string | null;
  last_service: string | null; messages_ok: boolean; people: { id: string; name: string }[];
  plans: { id: string; person_id: string; name: string; service_ids?: string[] }[] }
type Slot = { day: string; start_time: string; end_time?: string; batch_schedule_id?: string; available?: boolean;
  max_capacity?: number; remaining_capacity?: number; available_staff?: { id: string; name: string }[];
  demo_seats_remaining?: number; now?: boolean }
type Options = { slots: Slot[]; closed: boolean; appointment_total: object | null }
type Saved = { sends_message?: boolean; owner_booking_id: string; booking_date: string; start_time: string; booking_status: string }
type RepeatRow = { date: string; start_time: string | null; problem: string | null }
const emptyOptions: Options = { slots: [], closed: false, appointment_total: null }
const weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function localParts(zone?: string) {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: zone,
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
    hourCycle: 'h23' }).formatToParts().map(part => [part.type, part.value]))
  return { date: [parts.year, parts.month, parts.day].join('-'),
    time: parts.hour + ':' + String(Math.floor(Number(parts.minute) / 5) * 5).padStart(2, '0') }
}

/** Every booking gets its own form, so nothing from the last client can leak into the next. */
export function QuickAdd({ seed, onClose }: { seed?: QuickAddSeed; onClose: () => void }) {
  const [round, setRound] = useState({ number: 0, seed })
  return <QuickAddForm key={round.number} seed={round.seed} onClose={onClose}
    onAnother={day => setRound(value => ({ number: value.number + 1, seed: { day } }))}/>
}

function QuickAddForm({ seed, onClose, onAnother }: {
  seed?: QuickAddSeed; onClose: () => void; onAnother: (day: string) => void
}) {
  const { merchant } = useSession()
  const online = useOnline()
  const services = useDashboardQuery<Service[]>('/merchants/me/quick-services').data?.filter(service => service.is_active) ?? []
  const [q, setQ] = useState('')
  const [typeName, setTypeName] = useState(false)
  const [client, setClient] = useState<Client | undefined>(() => seed?.client ? {
    id: seed.client.id, name: seed.client.name, last_four: seed.client.lastFour,
    last_visit: null, last_service: null, last_service_id: seed.serviceId ?? null,
    people: seed.people ?? (seed.person ? [seed.person] : []), plans: [], messages_ok: seed.client.messagesOkay,
  } : undefined)
  const [matches, setMatches] = useState<Client[]>([])
  const [person, setPerson] = useState(seed?.person?.id ?? '')
  const [serviceId, setService] = useState(seed?.serviceId ?? '')
  const [all, setAll] = useState(false)
  const [day, setDay] = useState(seed?.day ?? '')
  const [timeMode, setTimeMode] = useState<'SUGGEST' | 'DAY' | 'OTHER'>(seed?.day ? 'DAY' : 'SUGGEST')
  const [pickedSlot, setSlot] = useState<Slot>()
  const [seedActive, setSeedActive] = useState(Boolean(seed?.batchId))
  const [staff, setStaff] = useState('')
  const [availability, setAvailability] = useState<{ key: string; data: Options }>()
  const [variant, setVariant] = useState('')
  const [extras, setExtras] = useState<string[]>([])
  const [addons, setAddons] = useState<string[]>([])
  const [fields, setFields] = useState<CustomField[]>([])
  const [answers, setAnswers] = useState<Record<string, string | boolean>>({})
  const [seatCount, setSeatCount] = useState(1)
  const [trial, setTrial] = useState(false)
  const [mode, setMode] = useState('')
  const [planChoice, setPlanChoice] = useState<string>()
  const [repeat, setRepeat] = useState(false)
  const [preview, setPreview] = useState<RepeatRow[]>()
  const [confirmOverride, setConfirmOverride] = useState(false)
  const [requestId] = useState(() => crypto.randomUUID())
  const [saved, setSaved] = useState<Saved[]>()
  const [savedName, setSavedName] = useState('')
  const [mayMessage, setMayMessage] = useState(false)
  const [draft, setDraft] = useState(false)
  const [givePlan, setGivePlan] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const local = localParts(merchant?.timezone)
  const nextDay = new Date(local.date + 'T12:00:00Z')
  nextDay.setUTCDate(nextDay.getUTCDate() + 1)
  const tomorrow = nextDay.toISOString().slice(0, 10)
  const clinic = merchant?.business_vertical === 'BEAUTY_CLINIC' || merchant?.business_vertical === 'HEALTH_WELLNESS'
  const service = services.find(item => item.id === serviceId)
  const batch = service?.booking_mode === 'BATCH'
  const custom = service?.booking_mode === 'CUSTOM_ORDER'
  const currentChoices = service?.appointment_options
  const covers = client?.plans.filter(plan => plan.person_id === person
    && plan.service_ids?.includes(serviceId)) ?? []
  const chosenPlan = planChoice === '' ? '' : covers.find(plan => plan.id === planChoice)?.id ?? covers[0]?.id ?? ''
  const serviceChips = services.slice().sort((a, b) => Number(b.id === client?.last_service_id) - Number(a.id === client?.last_service_id)).slice(0, 6)
  const availabilityKey = JSON.stringify([serviceId, day, variant, extras, addons])
  const options = availability?.key === availabilityKey ? availability.data : emptyOptions
  const loading = !!serviceId && availability?.key !== availabilityKey
  const slot = pickedSlot ?? (seedActive && seed?.batchId
    ? options.slots.find(item => item.batch_schedule_id === seed.batchId) : undefined)
  const displayedSlots = !batch && !day ? options.slots.slice(0, 5) : options.slots

  useEffect(() => {
    if (client || q.trim().length < 3) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => void api.get<Client[]>('/merchants/me/clients/suggest',
      { params: { q }, signal: controller.signal }).then(({ data }) => setMatches(data))
      .catch(error => { if (!controller.signal.aborted) setError(errorMessage(error)) }), 180)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [q, client])

  useEffect(() => {
    if (!serviceId) return
    const controller = new AbortController()
    void api.get<CustomField[]>('/merchants/me/quick-services/' + serviceId + '/questions', { signal: controller.signal })
      .then(({ data }) => setFields(data)).catch(error => { if (!controller.signal.aborted) setError(errorMessage(error)) })
    return () => controller.abort()
  }, [serviceId])

  useEffect(() => {
    if (!serviceId) return
    const controller = new AbortController()
    void api.get<Options>('/merchants/me/next-free', { params: { service_id: serviceId, day: day || null,
      variant_id: variant || null, additional_service_ids: extras, add_on_ids: addons },
      paramsSerializer: { indexes: null }, signal: controller.signal })
      .then(({ data }) => setAvailability({ key: availabilityKey, data }))
      .catch(error => {
        if (!controller.signal.aborted) {
          setAvailability({ key: availabilityKey, data: emptyOptions }); setError(errorMessage(error))
        }
      })
    return () => controller.abort()
  }, [serviceId, day, variant, extras, addons, availabilityKey])

  function chooseService(id: string) {
    setSeedActive(false); setService(id); setSlot(undefined); setStaff(''); setSeatCount(1); setTrial(false); setMode(''); setPlanChoice(undefined)
    setVariant(''); setExtras([]); setAddons([]); setAnswers({}); setFields([]); setAvailability(undefined); setPreview(undefined)
    setTimeMode(day ? 'DAY' : 'SUGGEST'); setError('')
  }
  function chooseSlot(item: Slot) {
    setSeedActive(false); setSlot(item); setStaff(item.available_staff?.some(member => member.id === seed?.staffId) ? seed?.staffId ?? '' : ''); setConfirmOverride(false); setPreview(undefined); setError('')
  }
  function chooseClient(item: Client) {
    setClient(item); setPerson(item.people[0]?.id ?? ''); setPreview(undefined)
    if (item.last_service_id && services.some(service => service.id === item.last_service_id)) chooseService(item.last_service_id)
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!service || busy || loading || !online) return
    const values = new FormData(event.currentTarget)
    const other = timeMode === 'OTHER'
    const chosenDay = other ? day || local.date : slot?.day
    const chosenTime = other || custom ? String(values.get('start') ?? '') : slot?.start_time
    if (!chosenDay || (!batch && !chosenTime) || (batch && !slot?.batch_schedule_id)) return
    const overCapacity = batch && slot?.remaining_capacity != null && seatCount > slot.remaining_capacity
    if ((overCapacity || (other && options.closed)) && !confirmOverride) { setConfirmOverride(true); return }
    const consent = values.has('consent')
    const paymentMode = repeat || chosenPlan ? 'VISIT' : mode || (slot?.now ? 'VISIT' : '')
    const name = client?.name ?? String(values.get('name'))
    const booking: Record<string, unknown> = {
      request_id: requestId, service_id: service.id, booking_date: chosenDay,
      ...(client ? { customer_id: client.id } : { customer_phone: q, customer_name: name }),
      ...(person === 'other' ? { person_name: values.get('person_name') } : person ? { person_id: person } : {}),
      customer_note: values.get('note') || null, whatsapp_consent: consent, custom_field_responses: answers,
      ...(options.appointment_total ? { expected_appointment: options.appointment_total,
        appointment: { variant_id: variant || null, additional_service_ids: extras, add_on_ids: addons } } : {}),
      ...(batch ? { batch_schedule_id: slot?.batch_schedule_id, seats: seatCount, use_demo_seat: trial,
        over_capacity: overCapacity, ...(seatCount > 1 ? { guest_names: Array.from({ length: seatCount },
          (_, index) => values.get('guest' + index)) } : {}) } : { start_time: chosenTime,
        ...(staff ? { staff_member_id: staff } : {}), ...(custom ? { end_time: values.get('end') } : {}), any_time: other || !!slot?.now }),
      ...(chosenPlan ? { client_plan_id: chosenPlan } : {}),
      ...(paymentMode ? { payment: { mode: paymentMode, ...(paymentMode === 'RECEIVED'
        ? { amount: values.get('received'), method: values.get('method') } : {}) } } : {}),
    }
    setError(''); setBusy(true)
    try {
      if (repeat) {
        const plan = { request_id: requestId, booking, weekdays: values.getAll('weekday').map(Number), count: Number(values.get('count')) }
        if (!preview) { const { data } = await api.post<RepeatRow[]>('/bookings/series/preview', plan); setPreview(data); return }
        const choices = preview.filter(row => values.has('keep' + row.date)).map(row => ({ date: row.date,
          start_time: values.get('time' + row.date) || null }))
        const { data } = await api.post<Saved[]>('/bookings/series', { ...plan, choices }); setSaved(data)
      } else {
        const { data } = await api.post<Saved>('/bookings/manual', booking); setSaved([data])
      }
      setSavedName(name); setMayMessage(consent || Boolean(client?.messages_ok)); invalidateDashboardQueries()
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }

  if (saved?.length) {
    const first = saved[0]
    return <><p role="status" className="my-4 font-semibold">{first.booking_status === 'CONFIRMED'
      ? 'Booked. ' : 'Time held for 30 minutes. '}{savedName}, {whenText(first.booking_date, first.start_time)}.
      {saved.length > 1 && ' ' + saved.length + ' visits added.'}</p>
      <div className="flex flex-wrap gap-2">{first.sends_message
        ? <p className="w-full text-sm">The WhatsApp message goes from your number.</p>
        : mayMessage && <button className="primary" onClick={() => setDraft(true)}>Send on WhatsApp</button>}
        <button className="secondary" onClick={() => onAnother(first.booking_date)}>Add another</button>
        <Link className="secondary" onClick={onClose} to={'/dashboard/bookings/' + first.owner_booking_id}>Open booking</Link></div>
      {draft && <MessageSheet id={first.owner_booking_id} name={savedName}
        kind={first.booking_status === 'PENDING_PAYMENT' ? 'PAYMENT_LINK' : 'CONFIRMED'}
        onClose={() => setDraft(false)} onTaskChanged={() => undefined}/>}</>
  }
  const canSave = !!service && (!!slot || timeMode === 'OTHER') && (!!client || (!typeName && q.trim().length >= 6))
  return <form onSubmit={event => void submit(event)} className="grid gap-4 py-3">
    <div><label>{typeName ? 'Client name' : 'Phone or name'}
      <input name="phone" type={typeName ? 'search' : 'tel'} inputMode={typeName ? 'text' : 'tel'}
        value={client ? client.name + ' · ' + client.last_four : q} onChange={event => {
          setQ(event.target.value); setClient(undefined); setPerson(''); setMatches([])
        }}/></label>
      <button type="button" className="min-h-11 text-sm underline" onClick={() => {
        setTypeName(!typeName); setClient(undefined); setQ(''); setPerson(''); setMatches([])
      }}>{typeName ? 'Type a phone number' : 'Type a name'}</button>
      {!client && matches.map(item => <button className="secondary block w-full text-left" type="button" key={item.id}
        onClick={() => chooseClient(item)}>{item.name} · {item.last_four}{item.last_service && ' · ' + item.last_service}
        {item.plans.length > 0 && ' · ' + item.plans[0].name}</button>)}
      {!typeName && !client && q.trim().length >= 6 && <label>Name<input name="name" required minLength={2} maxLength={160}/></label>}
    </div>
    {client && client.people.length > 1 && <fieldset><legend>Who comes?</legend>
      <div className="flex flex-wrap gap-2">{client.people.map(item => <button key={item.id} type="button"
        className={person === item.id ? 'primary' : 'secondary'} aria-pressed={person === item.id}
        onClick={() => setPerson(item.id)}>{item.name}</button>)}
        <button type="button" className="secondary" onClick={() => setPerson('other')}>+ Someone else</button></div>
      {person === 'other' && <label>Their name<input name="person_name" required minLength={2} maxLength={160}/></label>}</fieldset>}
    <fieldset><legend>Service</legend><div className="flex flex-wrap gap-2">
      {serviceChips.map(item => <button type="button" key={item.id} className={serviceId === item.id ? 'primary' : 'secondary'}
        aria-pressed={serviceId === item.id} onClick={() => chooseService(item.id)}>{item.title}</button>)}
      <button type="button" className="secondary" onClick={() => setAll(!all)}>All services</button></div>
      {all && <label>Service<select aria-label="Service" value={serviceId} onChange={event => chooseService(event.target.value)}>
        <option value="">Choose a service</option>{services.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>}</fieldset>
    {service && <fieldset><legend>Time</legend><div className="flex flex-wrap gap-2">
      {!batch && !custom && <button type="button" className={slot?.now ? 'primary' : 'secondary'} onClick={() => {
        setDay(''); setTimeMode('SUGGEST'); chooseSlot({ day: local.date, start_time: local.time, now: true })
      }}>Now</button>}
      {timeMode !== 'OTHER' && displayedSlots.map(item => <button type="button"
        key={[item.day, item.start_time, item.batch_schedule_id].join(':')}
        className={slot === item ? 'primary' : 'secondary'} aria-pressed={slot === item} onClick={() => chooseSlot(item)}>
        {item.day === local.date ? 'Today ' + displayTime(item.start_time) : item.day === tomorrow ? 'Tomorrow ' + displayTime(item.start_time) : whenText(item.day, item.start_time)}
        {item.remaining_capacity != null && ' · ' + item.remaining_capacity + ' seats'}</button>)}
      <button type="button" className="secondary" onClick={() => { setTimeMode('DAY'); setDay(day || local.date); setSlot(undefined); setPreview(undefined); setConfirmOverride(false) }}>Pick a day</button>
      {!batch && !custom && <button type="button" className="secondary" onClick={() => {
        setTimeMode('OTHER'); setDay(day || local.date); setSlot(undefined); setConfirmOverride(false)
      }}>Other time</button>}</div>
      {timeMode !== 'SUGGEST' && <label>Date<input type="date" min={local.date} value={day} required
        onChange={event => { setSeedActive(false); setDay(event.target.value); setSlot(undefined); setPreview(undefined); setConfirmOverride(false) }}/></label>}
      {(timeMode === 'OTHER' || (custom && slot)) && <label>From<TimeInput name="start" required/></label>}
      {custom && slot && <label>Until<TimeInput name="end" required/></label>}
      {loading && <p role="status">Loading available times…</p>}</fieldset>}
    {(slot?.available_staff?.length ?? 0) > 1 && <label>Staff<select value={staff} onChange={event => setStaff(event.target.value)}>
      <option value="">Anyone free</option>{slot?.available_staff?.map(member => <option key={member.id} value={member.id}>{member.name}</option>)}</select></label>}
    {service && <details><summary className="min-h-11 cursor-pointer py-3 font-semibold">More options</summary>
      <div className="grid gap-3">
        {!!currentChoices?.variants.length && <label>Variant<select value={variant} onChange={event => { setVariant(event.target.value); setSlot(undefined) }}>
          <option value="">Standard</option>{currentChoices.variants.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label>}
        {currentChoices?.add_ons.map(item => <label key={item.id}><input type="checkbox" checked={addons.includes(item.id)}
          disabled={!addons.includes(item.id) && addons.length >= 3} onChange={event => {
            setAddons(event.target.checked ? [...addons, item.id] : addons.filter(id => id !== item.id)); setSlot(undefined)
          }}/> {item.label}</label>)}
        {currentChoices?.allow_combination && services.filter(item => item.id !== serviceId &&
          item.appointment_options?.allow_combination && !item.appointment_options.variants.length && !item.appointment_options.add_ons.length)
          .map(item => <label key={item.id}><input type="checkbox" checked={extras.includes(item.id)}
            disabled={!extras.includes(item.id) && extras.length >= 3} onChange={event => {
              setExtras(event.target.checked ? [...extras, item.id] : extras.filter(id => id !== item.id)); setSlot(undefined)
            }}/> {item.title}</label>)}
        {!clinic && <label>Note<textarea name="note" maxLength={500}/></label>}
        {fields.filter(field => field.field_type !== 'FILE_UPLOAD').map(field => <label key={field.id}>{field.field_label}
          {field.field_type === 'BOOLEAN' ? <input type="checkbox" checked={Boolean(answers[field.field_label])}
            onChange={event => setAnswers({ ...answers, [field.field_label]: event.target.checked })}/> :
            field.field_type === 'DROPDOWN' ? <select value={String(answers[field.field_label] ?? '')}
              onChange={event => setAnswers({ ...answers, [field.field_label]: event.target.value })}>
                <option value="">Choose</option>{field.options?.map(value => <option key={value}>{value}</option>)}</select> :
              <input value={String(answers[field.field_label] ?? '')} onChange={event => setAnswers({ ...answers, [field.field_label]: event.target.value })}/>}</label>)}
        {batch && !!service.demo_seats_per_session && <label><input type="checkbox" checked={trial}
          onChange={event => { setTrial(event.target.checked); if (event.target.checked) setSeatCount(1) }}/> Trial seat</label>}
        {batch && !trial && <label>Seats<select value={seatCount} onChange={event => {
          setSeatCount(Number(event.target.value)); setConfirmOverride(false)
        }}>{[1, 2, 3, 4, 5, 6].map(count => <option key={count}>{count}</option>)}</select></label>}
        {batch && seatCount > 1 && Array.from({ length: seatCount }, (_, index) => <label key={index}>Guest {index + 1}
          <input name={'guest' + index} required maxLength={160} defaultValue={index === 0 ? client?.people.find(item => item.id === person)?.name ?? client?.name : ''}/></label>)}
        {!!person && person !== 'other' && <button type="button" className="secondary" onClick={() => setGivePlan(true)}>Give a plan</button>}
        {covers.length > 0 && <label>Use plan<select value={chosenPlan} onChange={event => setPlanChoice(event.target.value)}>
          {covers.map(plan => <option key={plan.id} value={plan.id}>{plan.name}</option>)}
          <option value="">Do not use a plan</option></select></label>}
        {!repeat && !chosenPlan && <label>Payment<select aria-label="Payment" value={mode} onChange={event => setMode(event.target.value)}>
          <option value="">{slot?.now ? 'Pay at visit' : 'Service default'}</option><option value="VISIT">Pay at visit</option>
          <option value="LINK">Send payment link</option><option value="RECEIVED">Already received</option></select></label>}
        {mode === 'RECEIVED' && !repeat && !chosenPlan && <><label>Amount<input required name="received" type="number" min="0.01" step="0.01"/></label>
          <label>Method<select name="method"><option value="UPI">UPI</option><option value="CASH">Cash</option>
            <option value="CARD">Card</option><option value="OTHER">Other</option></select></label></>}
        <label><input type="checkbox" checked={repeat} onChange={event => { setRepeat(event.target.checked); setPreview(undefined) }}/> Repeat</label>
        {repeat && <><fieldset><legend>Weekdays</legend><div className="flex flex-wrap gap-2">{weekdays.map((name, index) =>
          <label key={name}><input type="checkbox" name="weekday" value={index} onChange={() => setPreview(undefined)}/> {name}</label>)}</div></fieldset>
          <label>How many visits<input name="count" type="number" min={2} max={24} defaultValue={2} required onChange={() => setPreview(undefined)}/></label>
          {preview && <ul className="space-y-2">{preview.map(row => <li key={row.date}>
            <label><input type="checkbox" name={'keep' + row.date} defaultChecked={!row.problem}/> {displayDate(row.date, merchant?.timezone, true)} · {row.problem || 'Free'}</label>
            {!batch && <input type="time" aria-label={'Time on ' + displayDate(row.date, merchant?.timezone, true)} name={'time' + row.date} defaultValue={row.start_time?.slice(0, 5)}/>}</li>)}</ul>}</>}
      </div></details>}
    {client?.messages_ok ? <p>Agreed to WhatsApp messages</p> : <label className="control-label items-start gap-2"><input type="checkbox" name="consent"/>
      The customer agreed to WhatsApp messages about their bookings</label>}
    {confirmOverride && <p role="alert" className="rounded-lg bg-amber-50 p-3">
      {batch ? 'This class is full (' + ((slot?.max_capacity ?? 0) - (slot?.remaining_capacity ?? 0)) + ' of ' + slot?.max_capacity + '). Add anyway?'
        : 'You are closed on this day. Add anyway?'}</p>}
    {givePlan && <GivePlanSheet person={person} onClose={() => setGivePlan(false)}
      onSaved={() => { setGivePlan(false); setMatches([]); setClient(undefined); setQ('') }}/>}
    {error && <p role="alert" className="text-red-700">{error}</p>}
    <button className="primary sticky bottom-0 w-full" disabled={!canSave || !online || busy || loading}>
      {busy ? 'Saving…' : confirmOverride ? 'Add anyway' : repeat ? preview ? 'Save visits' : 'Preview dates' : 'Add booking'}</button>
  </form>
}
