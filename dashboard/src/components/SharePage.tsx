import { useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'

import { api, errorMessage } from '../lib/api'
import { useSession } from '../lib/session'
import { displayDate } from '../lib/time'
import { useDashboardQuery } from '../lib/useDashboardQuery'

type Choice = { id: string; title: string; type: 'services' | 'plans' }
type Change = { id: string; draft: { kind: string; booking_date: string } }
const groupKinds: Record<string,string> = { tomorrow: "Tomorrow’s timetable", CHANGE_SESSION: 'Class time changed',
  CANCEL_SESSION: 'Class cancelled', BLOCK_DAY: 'Studio closed', BLOCK_HOURS: 'Studio closed for a few hours' }

function dateLocal(timeZone?: string) {
  return new Intl.DateTimeFormat('en-CA', { timeZone, year:'numeric', month:'2-digit', day:'2-digit' }).format()
}

export function SharePage({ full = false }: { full?: boolean }) {
  const { merchant } = useSession()
  const { data: share, error } = useDashboardQuery<{ url: string; qr_image: string }>('/merchants/me/share')
  const { data: choices } = useDashboardQuery<Choice[]>('/merchants/me/share/choices', undefined, full)
  const { data: changes } = useDashboardQuery<Change[]>('/merchants/me/schedule-exceptions', undefined, full)
  const [query] = useSearchParams()
  const [message, setMessage] = useState('')
  const [failure, setFailure] = useState('')
  const [serviceLink, setServiceLink] = useState('')
  const [free, setFree] = useState('')
  const [group, setGroup] = useState(query.get('change') ?? 'tomorrow')
  const [groupDraft, setGroupDraft] = useState('')
  const [day, setDay] = useState(() => dateLocal(merchant?.timezone))
  const today = dateLocal(merchant?.timezone)
  const next = new Date(today + 'T00:00:00Z'); next.setUTCDate(next.getUTCDate() + 1)
  const tomorrow = next.toISOString().slice(0, 10)
  const url = share?.url ?? ''

  async function copy(text: string, done: string) {
    if (!text) return
    try { await navigator.clipboard.writeText(text); setMessage(done) }
    catch { setMessage('Select the link or text to copy it manually.') }
  }
  async function shareStore() {
    if (!navigator.share) { await copy(url, 'Booking link copied.'); return }
    try { await navigator.share({ url }) } catch (error) {
      if (!(error instanceof DOMException && error.name === 'AbortError')) setFailure('Sharing was unavailable. You can copy the link.')
    }
  }
  async function freeTimes(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setFailure(''); setFree('')
    try { const { data } = await api.get<{text:string}>('/merchants/me/share/free-times',
      { params: { service_id: new FormData(event.currentTarget).get('service'), day } }); setFree(data.text) }
    catch (error) { setFailure(errorMessage(error)) }
  }
  async function prepareGroup() {
    setFailure('')
    const selection = changes?.find(item => item.id === group)
    try { const { data } = await api.get<{text:string}>('/merchants/me/share/group', { params: {
      kind: selection?.draft.kind ?? 'tomorrow', exception_id: selection?.id,
    } }); setGroupDraft(data.text) } catch (error) { setFailure(errorMessage(error)) }
  }
  return <div className="space-y-4"><section className="panel mt-7"><h2>Share your booking page</h2>
    {share && <><label className="mt-4 block">Public booking link<input readOnly value={url} onFocus={event => event.target.select()}/></label>
      <div className="mt-4 flex flex-wrap gap-3"><button className="primary" onClick={() => void copy(url, 'Booking link copied.')}>Copy link</button>
        <button className="secondary" onClick={() => void shareStore()}>Share</button></div></>}
  </section>
  {share && <section className="panel"><h2>Booking page QR code</h2>
    <img className="my-3 h-48 w-48" src={share.qr_image} width={192} height={192} alt="QR code for your public booking page"/>
    <a className="secondary" download="booking-page-qr.png" href={share.qr_image}>Download QR PNG</a>
  </section>}
  {full && share && <>
    <section className="panel"><h2>One service or plan</h2><label>Choose a service or plan<select value={serviceLink}
      onChange={event => setServiceLink(event.target.value)}><option value="">Choose</option>
      {choices?.map(item => <option key={item.id} value={url + '/' + item.type + '/' + item.id}>{item.title}</option>)}</select></label>
      {serviceLink && <><input aria-label="Service or plan link" readOnly value={serviceLink}/>
        <button className="secondary" onClick={() => void copy(serviceLink, 'Link copied.')}>Copy link</button></>}</section>
    <section className="panel" id="free-times"><h2>Free times</h2><form onSubmit={event => void freeTimes(event)} className="grid gap-3 py-3">
      <label>Service<select name="service" required><option value="">Choose</option>{choices?.filter(item => item.type === 'services').map(item =>
        <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
      <div className="flex gap-2"><button type="button" className="secondary" onClick={() => setDay(today)}>Today</button>
        <button type="button" className="secondary" onClick={() => setDay(tomorrow)}>Tomorrow</button></div>
      <label>Date<input type="date" required value={day} min={today} onChange={event => setDay(event.target.value)}/></label>
      <button className="primary">Show free times</button></form>
      {free && <><label>Free times text<textarea rows={3} value={free} onChange={event => setFree(event.target.value)}/></label>
        <button className="secondary" onClick={() => void copy(free, 'Text copied.')}>Copy text</button></>}</section>
    <section className="panel" id="group"><h2>Update for your WhatsApp group</h2>
      <p>typein cannot post in groups. Copy the text and paste it.</p>
      <label>Update<select value={group} onChange={event => setGroup(event.target.value)}>
        <option value="tomorrow">{groupKinds.tomorrow}</option>{changes?.filter(item => groupKinds[item.draft.kind]).map(item =>
          <option key={item.id} value={item.id}>{groupKinds[item.draft.kind]} · {displayDate(item.draft.booking_date, merchant?.timezone)}</option>)}</select></label>
      <button className="secondary" onClick={() => void prepareGroup()}>Prepare text</button>
      {groupDraft && <><label>Group text<textarea rows={6} value={groupDraft} onChange={event => setGroupDraft(event.target.value)}/></label>
        <button className="secondary" onClick={() => void copy(groupDraft, 'Text copied.')}>Copy text</button></>}</section>
    <section className="panel"><h2>Bio text</h2><p>Book online: {url}</p>
      <button className="secondary" onClick={() => void copy('Book online: ' + url, 'Bio text copied.')}>Copy bio text</button></section>
  </>}
  {(error || failure) && <p role="alert">{error || failure}</p>}
  {message && <p role="status" className="owner-save-status">{message}</p>}</div>
}
