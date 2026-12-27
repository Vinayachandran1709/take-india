import { useState } from 'react'
import { Link } from 'react-router-dom'

import { ManyServices } from '../components/ManyServices'
import { api, errorMessage } from '../lib/api'
import { useConfirm } from '../lib/confirm'
import { installHelp, useInstall } from '../lib/install'
import { useDashboardQuery } from '../lib/useDashboardQuery'

type Summary = { steps:boolean[]; completed:number; hidden:boolean; store_url:string;
  go_live:{test_booking:boolean; link_copied:boolean; alerts:boolean; installed:boolean};
  candidate:{id:string;reference:string} | null }
const steps = [
  ['Business type','/dashboard/settings'], ['Your details','/dashboard/settings'],
  ['Services or classes','/dashboard/services'], ['Timings, staff, limits','/dashboard/settings'],
  ['Payment','/dashboard/settings'], ['Common questions','/dashboard/questions'],
  ['Clients and existing bookings','/dashboard/clients'], ['Go live','#go-live'],
]
const path = '/merchants/me/setup'

export function SetupPage() {
  const {data, error:loadError, reload} = useDashboardQuery<Summary>(path)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [message,setMessage] = useState('')
  const [multi,setMulti] = useState(false)
  const { installed } = useInstall()
  const confirm = useConfirm()

  async function mark(name: string) {
    if (busy) return false
    setBusy(true);setError('')
    try {
      await api.put(path + '/mark', {mark:name, request_id:crypto.randomUUID()})
      reload();setMessage('Setup saved.');return true
    } catch (failure) {setError(errorMessage(failure));return false}
    finally {setBusy(false)}
  }

  async function copy() {
    if (!data || busy) return
    try {
      await navigator.clipboard.writeText(data.store_url)
      if (await mark('link_copied')) setMessage('Store link copied.')
    } catch {setError('Select and copy the store address.')}
  }

  async function testBooking() {
    if (!data || busy) return
    // Open a blank tab during the tap and set its location only after the server saves the start.
    const tab = window.open('about:blank', '_blank')
    if (tab) tab.opener = null
    if (await mark('start_test')) {
      if (tab) tab.location.href = data.store_url
      else setError('Open the store address below to make a test booking.')
      return
    }
    tab?.close()
  }

  async function cancel() {
    const candidate = data?.candidate
    if (!candidate || busy || !(await confirm('Cancel booking ' + candidate.reference + ' only if it is the test you just made.')).confirmed) return
    setBusy(true);setError('')
    try { await api.post(path+'/test/'+candidate.id+'/cancel');reload();setMessage('Test booking cancelled.') }
    catch (failure) {setError(errorMessage(failure))}
    finally {setBusy(false)}
  }

  if (!data) return loadError ? <p role="alert">{loadError}</p> : <p role="status">Loading setup…</p>
  return <div className="mx-auto max-w-4xl space-y-4"><h1 className="text-2xl font-bold">Finish setting up</h1><p>{data.completed} of 8</p>
    <ol className="space-y-3">{steps.map(([name,url],index)=><li className="panel space-y-2" key={name}>
      <div className="flex justify-between gap-2"><h2>{index+1}. {name}</h2><span className="tag">{data.steps[index]?'Done':'To do'}</span></div>
      {url.startsWith('#') ? <a className="secondary" href={url}>Open {name}</a> : <Link className="secondary" to={url}>Open {name}</Link>}
      {index===2 && <button className="secondary ml-2" onClick={()=>setMulti(value=>!value)}>Add several services</button>}
      {index===4 && !data.steps[index] && <button className="secondary ml-2" disabled={busy} onClick={()=>void mark('no_advance')}>I don't take advance payment</button>}
      {index===6 && !data.steps[index] && <button className="secondary ml-2" disabled={busy} onClick={()=>void mark('starting_new')}>I'm starting new</button>}
      {index===2 && multi && <ManyServices/>}
    </li>)}</ol>
    <section className="panel space-y-3" id="go-live"><h2>Go live</h2><ol>
      <li>Test booking: {data.go_live.test_booking?'Done':'To do'}</li>
      <li>Link copied: {data.go_live.link_copied?'Done':'To do'}</li>
      <li>WhatsApp alerts confirmed: {data.go_live.alerts?'Done':'To do'}</li>
      <li>typein added to the phone: {data.go_live.installed?'Done':'To do'}</li>
    </ol>
    <button className="primary w-full" disabled={busy} onClick={()=>void testBooking()}>{busy?'Saving…':'Test booking'}</button>
    {data.candidate && <p>Newest after opening the store: <Link className="underline" to={'/dashboard/bookings/'+data.candidate.id}>{data.candidate.reference}</Link></p>}
    {data.candidate && <button className="secondary" disabled={busy} onClick={()=>void cancel()}>Cancel this test booking</button>}
    <button className="secondary" onClick={reload}>Check for a new booking</button>
    <label>Store address<input readOnly value={data.store_url} onFocus={event=>event.currentTarget.select()}/></label>
    <button className="secondary" disabled={busy} onClick={()=>void copy()}>Copy link</button>
    {!data.go_live.alerts && <Link to="/dashboard/settings" className="secondary">Confirm WhatsApp alerts</Link>}
    {!data.go_live.installed && <><p>{installHelp()}</p>
      <button className="secondary" disabled={busy} onClick={()=>void mark('installed')}>{installed?'Confirm typein is installed':"I've added typein to my phone"}</button></>}
    </section>
    <button className="secondary" disabled={busy} onClick={()=>void mark(data.hidden?'show':'hide')}>{data.hidden?'Show on Today':'Hide from Today'}</button>
    {error && <p role="alert">{error}</p>}{message && <p role="status" className="owner-save-status">{message}</p>}
  </div>
}
