import { TimeInput } from '../components/TimeInput'
import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { HelpButton } from '../components/HelpButton'
import { SharePage } from '../components/SharePage'
import { ServicePaymentFields } from '../components/ServicePaymentFields'
import { businessTypeChoices, businessWords } from '../lib/business-types'
import { useSession } from '../lib/session'
import { api, errorMessage } from '../lib/api'
import type { Merchant, PaymentMode, Service } from '../lib/types'

type Setup = { merchant: Merchant; first_service: Service | null }


function BusinessDetails({ initial, onSave, busy }: { initial: Merchant; onSave: (value: unknown) => void; busy: boolean }) {
  const [slug, setSlug] = useState(/^draft-[a-f0-9]{24}$/.test(initial.slug) ? '' : initial.slug)
  const [check, setCheck] = useState<{ slug: string; message: string }>({ slug: '', message: '' })
  const valid = slug.length >= 3 && slug.length <= 30 && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug)
  useEffect(() => {
    if (!valid || slug === initial.slug) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      api.get<{ available: boolean }>('/auth/slug-available', { params: { slug }, signal: controller.signal })
        .then(({ data }) => { if (!controller.signal.aborted) setCheck({ slug, message: data.available ? 'Link name available' : 'Link name unavailable' }) })
        .catch(() => { if (!controller.signal.aborted) setCheck({ slug, message: 'Availability will be checked when you save.' }) })
    }, 300)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [slug, valid, initial.slug])
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    onSave({ business_name: values.get('business_name'), owner_name: values.get('owner_name'),
      phone_number: values.get('phone'), city: values.get('city'), business_vertical: values.get('vertical'), slug })
  }
  return <form onSubmit={submit} className="mt-6 grid gap-4 sm:grid-cols-2"><fieldset disabled={busy} className="contents">
    <label>Business type<select required aria-label="Business type" name="vertical" defaultValue={initial.business_vertical ?? ''}><option value="">Choose your business</option>{businessTypeChoices.map(([value, { label }]) => <option key={value} value={value}>{label}</option>)}</select></label>
    <label>Business name<input required name="business_name" minLength={2} maxLength={160} defaultValue={initial.business_name === 'Business setup' ? '' : initial.business_name} /></label>
    <label>Owner name<input required name="owner_name" minLength={2} maxLength={120} defaultValue={initial.owner_name === 'Account owner' ? '' : initial.owner_name} /></label>
    <label>Business WhatsApp number (customers message this number)<input required name="phone" type="tel" defaultValue={initial.phone_number} /></label>
    <label>City<input required name="city" minLength={2} maxLength={120} defaultValue={initial.city ?? ''} /></label>
    <label>Booking link name<input required name="slug" minLength={3} maxLength={30} pattern="[a-z0-9]+(?:-[a-z0-9]+)*" value={slug} onChange={event => setSlug(event.target.value.toLowerCase())} autoCapitalize="none" autoComplete="off" /></label>
    <p role="status" className="sm:col-span-2 text-sm">{slug === initial.slug ? 'Your current link name' : !valid ? 'Use 3–30 lowercase letters, numbers and separated hyphens.' : check.slug === slug ? check.message : 'Checking link name…'} You can change this until your first booking. Old links will keep working.</p>
    <button className="primary sm:col-span-2" disabled={!valid || busy}>{busy ? 'Saving…' : 'Save business details'}</button>
  </fieldset></form>
}

function FirstServiceForm({ merchant, onSave, busy }: { merchant: Merchant; onSave: (value: unknown) => void; busy: boolean }) {
  const [mode, setMode] = useState<string>(businessWords(merchant.business_vertical).start)
  const [customHours,setCustomHours] = useState(false)
  const [paymentMode, setPaymentMode] = useState<PaymentMode>('NONE')
  const [days, setDays] = useState<number[]>([])
  const [demo, setDemo] = useState(false)
  const [monthly,setMonthly] = useState(false)
  const [error, setError] = useState('')
  const names = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    if (mode === 'BATCH' && days.length === 0) { setError('Choose at least one class day.'); return }
    setError('')
    const capacity = mode === 'BATCH' ? Number(values.get('capacity')) : null
    onSave({ owner_provides_services: values.get('owner_service') === 'yes', ...(!demo && paymentMode !== 'NONE' ? { upi_id: values.get('upi_id'), upi_payee_name: values.get('upi_payee_name') } : {}), service: { title: values.get('title'), category: mode === 'BATCH' ? 'Classes' : 'Services',
      booking_mode: mode, price: demo ? '0' : values.get('price'), payment_mode: demo ? 'NONE' : paymentMode, advance_token_amount: values.get('advance') || '0',
      duration_minutes: mode === 'APPOINTMENT' ? Number(values.get('duration')) : null, max_capacity: capacity,
      is_free_demo: demo, staff_member_ids: [] },
    monthly_fee: mode === 'BATCH' && monthly ? values.get('monthly_fee') : null,
    classes: mode === 'BATCH' ? days.map(day => ({ day_of_week: day, start_time: values.get('start'), end_time: values.get('end'), max_capacity: capacity })) : [],
    teacher_name: mode === 'BATCH' ? String(values.get('teacher') ?? '').trim() || null : null,
    hours: { days: names.map((_, day) => ({ day_of_week: day, is_closed: customHours && values.has('closed'+day),
      open_time: customHours && values.has('closed'+day) ? null : values.get(customHours ? 'open'+day : 'opening'), close_time: customHours && values.has('closed'+day) ? null : values.get(customHours ? 'close'+day : 'closing') })) } })
  }
  return <form onSubmit={submit} className="mt-6 grid gap-4 sm:grid-cols-2"><fieldset disabled={busy} className="contents">
    <label>First service name<input required name="title" minLength={2} maxLength={160} placeholder={mode === 'BATCH' ? 'Morning yoga' : 'Haircut'} /></label>
    <label>Do you personally provide services?<select name="owner_service" required defaultValue=""><option disabled value="">Choose yes or no</option><option value="yes">Yes, add me to staff</option><option value="no">No</option></select></label>
    <label>Type<select aria-label="Type" value={mode} onChange={event => { setMode(event.target.value); setDemo(false) }}><option value="APPOINTMENT">Appointment</option><option value="BATCH">Class</option></select></label>
    <label>Price (₹)<input required name="price" type="text" inputMode="numeric" pattern="[0-9]+" disabled={demo} /></label>
    <ServicePaymentFields mode={paymentMode} onChange={setPaymentMode} disabled={demo} />
    {mode === 'APPOINTMENT' ? <label>Duration (minutes)<input required name="duration" type="number" min="1" defaultValue="30" /></label> : <>
      <label className="control-label"><input type="checkbox" checked={monthly} onChange={event=>setMonthly(event.target.checked)}/> Monthly classes</label>
      {monthly && <label>Monthly fee (₹)<input name="monthly_fee" type="number" min="1" step="1" required/></label>}
      <label>Seats per class<input required name="capacity" type="number" min="1" /></label>
      <label>Teacher (optional)<input name="teacher" minLength={2} maxLength={120} /></label>
      <label>Class starts<TimeInput required name="start" /></label><label>Class ends<TimeInput required name="end" /></label>
      <fieldset className="sm:col-span-2"><legend>Class days</legend><div className="mt-2 flex flex-wrap gap-3">{names.map((name, day) => <label className="control-label flex items-start gap-2" key={name}><input type="checkbox" checked={days.includes(day)} onChange={event => setDays(event.target.checked ? [...days, day].sort() : days.filter(value => value !== day))} />{name}</label>)}</div></fieldset>
      <label className="sm:col-span-2 control-label flex items-start gap-2"><input type="checkbox" checked={demo} onChange={event => setDemo(event.target.checked)} />Free trial class: ₹0, one free trial per person</label>
    </>}
    <p className="sm:col-span-2 text-sm">Weekly business hours default to Monday–Sunday, 10:00 AM–8:00 PM. Adjust these times now or review individual days in Business settings later. Class days extend to fit the class.</p>
    <label className="sm:col-span-2"><input type="checkbox" checked={customHours} onChange={event => setCustomHours(event.target.checked)}/> Set different hours by day</label>
    {customHours ? names.map((name, day) => <fieldset key={day} className="rounded-xl border p-3"><legend>{name}</legend>
      <label><input type="checkbox" name={'closed'+day} disabled={mode === 'BATCH' && days.includes(day)} /> Closed</label>
      <label>Opens<TimeInput required name={'open'+day} defaultValue="10:00"/></label>
      <label>Closes<TimeInput required name={'close'+day} defaultValue="20:00"/></label>
    </fieldset>) : <><label>Business opens<TimeInput required name="opening" defaultValue="10:00" /></label><label>Business closes<TimeInput required name="closing" defaultValue="20:00" /></label></>}
    {!demo && paymentMode !== 'NONE' && <><label>UPI ID<input required name="upi_id" maxLength={255} /></label><label>Payee name<input required name="upi_payee_name" minLength={2} maxLength={120} /></label></>}
    {error && <p role="alert" className="sm:col-span-2 text-red-700">{error}</p>}
    <button className="primary sm:col-span-2" disabled={busy}>{busy ? 'Saving…' : 'Save first service'}</button>
  </fieldset></form>
}

export function OnboardingPage() {
  const session = useSession()
  const [setup, setSetup] = useState<Setup | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    api.get<Setup>('/onboarding', { signal: controller.signal }).then(({ data }) => { if (!controller.signal.aborted) setSetup(data) })
      .catch(error => { if (!controller.signal.aborted) setError(errorMessage(error)) })
    return () => controller.abort()
  }, [])
  async function save(path: string, value: unknown) {
    if (busy) return
    setBusy(true); setError('')
    try {
      const { data } = await api.post<Setup>(`/onboarding/${path}`, value)
      setSetup(data); session.accept(data.merchant)
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }
  const current = setup?.merchant
  const cutoff = current?.change_cutoff_hours ?? 24
  const helpPage = {
    profile: 'Set up, your business', service: 'Set up, first service',
    policy: 'Set up, booking changes', complete: 'Set up, finished',
  }[current?.onboarding_status ?? 'profile']
  return <main className="min-h-svh bg-[#f4f7f5] px-5 py-10"><div className="mx-auto max-w-3xl">
    <div className="flex items-center justify-between gap-3"><p className="font-bold text-[#176848]">typein</p><HelpButton page={helpPage}/></div>
    <h1 className="mt-3 text-3xl font-bold">{!current ? 'Loading your setup…' : current.onboarding_status === 'complete' ? 'Setup saved' : current.onboarding_status === 'profile' ? 'Step 2 of 4 · Your business' : current.onboarding_status === 'service' ? 'Step 3 of 4 · First service' : 'Step 4 of 4 · Booking changes'}</h1>
    {error && <p role="alert" className="mt-5 rounded-xl bg-red-50 p-4 text-red-700">{error}</p>}
    {current?.billing?.locked ? <section className="panel mt-6"><p>Your trial or subscription needs attention before setup can continue.</p><Link className="primary mt-4" to="/dashboard/billing">Open billing</Link></section> : <>
      {current?.onboarding_status === 'profile' && <section className="panel mt-6"><BusinessDetails initial={current} busy={busy} onSave={value => void save('identity', value)} /></section>}
      {current?.onboarding_status === 'service' && <section className="panel mt-6"><FirstServiceForm merchant={current} busy={busy} onSave={value => void save('first-service', value)} /></section>}
      {current?.onboarding_status === 'policy' && <section className="panel mt-6"><p>Customers may cancel or reschedule only when strictly more time than this cutoff remains. At exactly the cutoff, owner action is required.</p><form className="mt-5 grid gap-4" onSubmit={event => { event.preventDefault(); void save('finish', { change_cutoff_hours: Number(new FormData(event.currentTarget).get('cutoff')), customer_cancellations_allowed: new FormData(event.currentTarget).has('cancel'), show_staff_to_customers: new FormData(event.currentTarget).has('staff') }) }}><label><input type="checkbox" name="cancel" defaultChecked={current.customer_cancellations_allowed !== false} /> Allow customer cancellations before the cutoff</label><label><input type="checkbox" name="staff" defaultChecked={current.show_staff_to_customers !== false} /> Let customers see and choose staff</label><p>Rescheduling stays available before the cutoff. Hidden staff are assigned internally.</p><label>Change cutoff<select aria-label="Change cutoff" name="cutoff" defaultValue={cutoff}>{[...new Set([0, 2, 6, 12, 24, 48, 72, cutoff])].sort((a, b) => a - b).map(value => <option key={value} value={value}>{value} hours</option>)}</select></label><button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Finish setup'}</button></form></section>}
      {current?.onboarding_status === 'complete' && <><p className="mt-4">Preview your booking link before sharing.</p><SharePage /><section className="panel mt-6"><h2>Before your first bookings</h2><ul className="mt-4 list-disc space-y-2 pl-5"><li>Check your services, staff and class timetable.</li><li>Check directions and payment settings. Images are optional.</li><li>Review weekly hours, prices and the unified cutoff.</li></ul><Link className="primary mt-5" to="/dashboard">Open dashboard</Link></section></>}
    </>}
  </div></main>
}
