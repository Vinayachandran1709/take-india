import { Link } from 'react-router-dom'
import { OwnerPinSettings } from '../components/OwnerPinSettings'
import { TimeInput } from '../components/TimeInput'
import { SharePage } from '../components/SharePage'
import { WhatsAppConnect } from '../components/WhatsAppConnect'
import { UpiSettings } from '../components/UpiSettings'
import { BookingRules } from '../components/BookingRules'
import { ProfilePhotos } from '../components/PhotoPicker'
import { Save } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { ContactChecks } from '../components/ContactChecks'
import { businessTypeChoices } from '../lib/business-types'
import { useSession } from '../lib/session'
import { ChangePolicySettings } from '../components/ChangePolicySettings'
import { WorkingWindows } from '../components/WorkingWindows'
import { api, errorMessage } from '../lib/api'
import { useConfirm } from '../lib/confirm'
import { useOnline } from '../lib/connection'
import type { Merchant, OperatingHour } from '../lib/types'
import { useDashboardQuery } from '../lib/useDashboardQuery'

const dayNames = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
const defaultHours: OperatingHour[] = dayNames.map((_, day) => ({ day_of_week: day, open_time: '10:00', close_time: '20:00', is_closed: false }))


export function SettingsPage() {
  const session = useSession()
  const confirm = useConfirm()
  const online = useOnline()
  const history = useDashboardQuery<{total:number}>('/merchants/me/bookings',{period:'all',limit:1})
  const profile = useDashboardQuery<Merchant>('/merchant/me')
  const schedule = useDashboardQuery<OperatingHour[]>('/operating-hours')
  const [savedMerchant, setMerchant] = useState<Merchant | null>(null)
  const [draftHours, setHours] = useState<OperatingHour[] | null>(null)
  const merchant = savedMerchant ?? profile.data
  const hours = draftHours ?? defaultHours.map(fallback => schedule.data?.find(item => item.day_of_week === fallback.day_of_week) ?? fallback)
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const loadError = profile.error || schedule.error
  if (!merchant || !schedule.data) return <div><h1 className="text-3xl font-bold">Business settings</h1>{loadError ? <p role="alert">Settings could not be loaded: {loadError} <button className="underline" onClick={() => { profile.reload(); schedule.reload() }}>Try again</button></p> : <div role="status" aria-label="Loading settings" className="panel mt-6 h-48 animate-pulse" />}</div>
  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !online) return
    const form = new FormData(event.currentTarget)
    const values: Record<string, unknown> = {}
    for (const name of ['business_name', 'owner_name', 'phone_number', 'timezone']) values[name] = form.get(name)
    for (const name of ['address', 'city', 'maps_url','area','owner_alert_phone','review_url']) values[name] = form.get(name) || null
    if (form.get('slug') && form.get('slug') !== merchant?.slug) {
      if (!(await confirm('Your old link and QR code will keep working. Change the address?')).confirmed) return
      values.slug = form.get('slug')
    }
    if (form.get('business_vertical')) values.business_vertical = form.get('business_vertical')
    const morning = form.get('morning_message_hour')
    values.morning_message_hour = morning === 'off' ? null : Number(morning)
    values.monthly_report_email = form.get('monthly_report_email') === 'on'
    setBusy(true); setMessage(''); setError('')
    try { const { data } = await api.patch<Merchant>('/merchant/me', values); setMerchant(data); setMessage('Profile saved.') }
    catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  async function saveHours() {
    if (busy || !online) return
    setBusy(true); setMessage(''); setError('')
    try {
      const days = hours.map(({ day_of_week, open_time, close_time, is_closed, additional_windows }) => ({
        day_of_week, is_closed, open_time: is_closed ? null : open_time,
        close_time: is_closed ? null : close_time, additional_windows: is_closed ? null : additional_windows ?? null,
      }))
      const { data } = await api.put<OperatingHour[]>('/operating-hours', { days })
      setHours(data)
      setMessage('Operating hours saved.')
    }
    catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  async function signOutOthers() {
    if (busy || !online || !(await confirm('Sign out every other phone?')).confirmed) return
    setBusy(true); setError(''); setMessage('')
    try {
      await api.post('/auth/sessions/sign-out-others')
      setMessage('Other phones signed out.')
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  return <div className="mx-auto max-w-5xl"><h1 className="text-3xl font-bold tracking-tight">Business settings</h1><p className="mt-2 text-[#68756e]">Times are shown in {merchant.timezone}.</p>
    <ContactChecks merchant={merchant} onChecked={() => { setMerchant(null); profile.reload(); void session.reload() }} />
    <WhatsAppConnect/>
    <ChangePolicySettings /><BookingRules merchant={merchant} onSaved={setMerchant} /><UpiSettings merchant={merchant} onSaved={setMerchant} /><SharePage key={merchant.slug} /><div id="photos"><ProfilePhotos merchant={merchant} onSaved={setMerchant} /></div>
    <div className="mt-8 grid gap-7 xl:grid-cols-2"><section className="panel"><h2>Profile</h2>
      <form onSubmit={saveProfile} className="mt-5 grid gap-4"><fieldset disabled={busy} className="contents">
        <label>Business name<input required name="business_name" minLength={2} maxLength={160} defaultValue={merchant.business_name} /></label>
        <label>Owner name<input required name="owner_name" minLength={2} maxLength={120} defaultValue={merchant.owner_name} /></label>
        <label>Business type<select name="business_vertical" defaultValue={merchant.business_vertical ?? ''}><option value="">Keep existing classification</option>{businessTypeChoices.map(([value, { label }]) => <option value={value} key={value}>{label}</option>)}</select></label>
        <label>Business WhatsApp number (customers message this number)<input required name="phone_number" type="tel" defaultValue={merchant.phone_number} /></label>
        <label>Store address · typein.co/<input name="slug" required disabled={history.data?.total !== 0} minLength={3} maxLength={30} pattern="[a-z0-9]+(?:-[a-z0-9]+)*" defaultValue={merchant.slug} /></label>
        <p>You can change this until your first booking. Old links keep working.</p>
        <label>Different WhatsApp number for your alerts (optional)<input name="owner_alert_phone" type="tel" defaultValue={merchant.owner_alert_phone ?? ''} placeholder="Uses the business phone if empty" /></label>
        <label>Area / neighbourhood<input name="area" maxLength={120} defaultValue={merchant.area ?? ''} /></label>
        <label>City<input name="city" minLength={2} maxLength={120} defaultValue={merchant.city ?? ''} /></label>
        <label>Address<textarea name="address" rows={3} defaultValue={merchant.address ?? ''} /></label>
        <label>Google Maps share URL (optional)<input type="url" name="maps_url" maxLength={2048} defaultValue={merchant.maps_url ?? ''} /></label>
        <p>In Google Maps choose Share and Copy link. If blank, saved place details still apply.</p>
        <label>Review link (optional)<input type="url" name="review_url" maxLength={2048}
          defaultValue={merchant.review_url ?? ''}/></label>
        <label>Morning message<select name="morning_message_hour" defaultValue={merchant.morning_message_hour === null ? 'off' : merchant.morning_message_hour ?? 8}>
          <option value="off">Off</option>{[6, 7, 8, 9, 10, 11].map(hour => <option key={hour} value={hour}>{hour} AM</option>)}
        </select></label>
        <label className="control-label"><input name="monthly_report_email" type="checkbox" defaultChecked={merchant.monthly_report_email ?? true}/> Monthly report by email</label>
        <label>Timezone<input required name="timezone" defaultValue={merchant.timezone} /></label>
        <button className="primary" disabled={busy}><Save size={17} /> Save profile</button>
      </fieldset></form></section>
      <section className="panel"><h2>Weekly operating hours</h2><fieldset disabled={busy} className="mt-5 space-y-3">{hours.map((row, index) => <div key={row.day_of_week} className="grid grid-cols-1 sm:grid-cols-[90px_minmax(0,1fr)_minmax(0,1fr)] items-center gap-2"><label className="control-label flex items-start gap-2 text-xs"><input type="checkbox" checked={!row.is_closed} onChange={event => setHours(hours.map((item, itemIndex) => itemIndex === index ? { ...item, is_closed: !event.target.checked } : item))} />{dayNames[row.day_of_week]}</label><TimeInput aria-label={`${dayNames[row.day_of_week]} opens`} disabled={row.is_closed} value={row.open_time ?? '10:00'} onChange={event => setHours(hours.map((item, itemIndex) => itemIndex === index ? { ...item, open_time: event.target.value } : item))} /><TimeInput aria-label={`${dayNames[row.day_of_week]} closes`} disabled={row.is_closed} value={row.close_time ?? '19:00'} onChange={event => setHours(hours.map((item, itemIndex) => itemIndex === index ? { ...item, close_time: event.target.value } : item))} /></div>)}</fieldset><button disabled={busy} onClick={() => void saveHours()} className="primary mt-5"><Save size={17} /> Save hours</button></section>
      <form className="panel" onSubmit={event => { event.preventDefault(); void saveHours() }}>
        <h2>Additional opening windows</h2>
        <p className="mb-4 text-sm">Set the first window above. Add later windows here for split shifts.</p>
        <fieldset disabled={busy} className="space-y-3">
          {hours.filter(row => !row.is_closed).map(row => <details key={row.day_of_week}>
            <summary>{dayNames[row.day_of_week]} · {row.additional_windows?.length ?? 0} additional</summary>
            <WorkingWindows label={dayNames[row.day_of_week]} windows={row.additional_windows ?? []}
              max={3} onChange={value => setHours(hours.map(item => item.day_of_week === row.day_of_week
                ? { ...item, additional_windows: value } : item))} />
          </details>)}
          <button className="primary">Save split hours</button>
        </fieldset>
      </form>
    </div>
    <Link className="secondary mt-6" to="/dashboard/setup">Open setup checklist</Link>
    <OwnerPinSettings configured={Boolean(merchant.settings_pin_set)} />
    <section className="panel mt-6"><h2>Sign-in</h2>
      <button className="secondary mt-3" disabled={busy || !online} onClick={() => void signOutOthers()}>
        {busy ? 'Saving…' : 'Sign out other phones'}
      </button>
    </section>
    {error && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-3 text-red-700">{error}</p>}
    {message && <p role="status" className="owner-save-status">{message}</p>}</div>
}
