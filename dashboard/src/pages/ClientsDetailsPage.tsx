import { isAxiosError } from 'axios'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { GivePlanSheet } from '../components/GivePlanSheet'
import { Sheet } from '../components/Sheet'
import { api, errorMessage } from '../lib/api'
import { useConfirm } from '../lib/confirm'
import { rupees } from '../lib/money'
import { useQuickAdd } from '../lib/quick-add'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import { displayDate, displayTime } from '../lib/time'

type Person = { id: string; name: string; active: boolean; note?: string }
type Visit = { id: string; date: string; time: string; title: string | null; status: string; booking?: boolean }
type Client = {
  id: string; name: string; phone: string; notes_allowed: boolean; people: Person[];
  message_allowed: boolean; offers_allowed: boolean; permission_since: string | null; offers_since: string | null;
  stopped_at: string | null; next_visit: { date: string } | null; past_count: number;
  plans: { id:string; name:string; paid_till: string | null; sessions_left: number | null }[];
  upcoming: Visit[]; past: Visit[]; money: { date: string; amount: string; kind: string }[];
}
const states: Record<string,string> = { CONFIRMED:'Confirmed', PAYMENT_UNDER_REVIEW:'Payment to check', COMPLETED:'Done', CANCELLED:'Cancelled', NO_SHOW:'Did not come', PENDING:'Waiting', CAME:'Came', DID_NOT_COME:'Didn’t come' }
const kinds: Record<string,string> = { ADVANCE:'Advance', VISIT:'Visit', PLAN:'Plan', REFUND:'Refund' }

function VisitList({ entries }: { entries: Visit[] }) {
  return entries.length ? <ul className="divide-y">{entries.map(row => <li className="py-2" key={row.id}>{row.booking === false ? <span>{row.title ?? 'Class'}</span> :
      <Link className="underline" to={'/dashboard/bookings/' + row.id}>{row.title ?? 'Visit'}</Link>}
    <p className="text-sm">{displayDate(row.date)} · {displayTime(row.time)} · {states[row.status] ?? 'Waiting'}</p></li>)}</ul>
    : <p>No visits to show.</p>
}

export function ClientsDetailsPage() {
  const { clientId } = useParams()
  return clientId ? <ClientFiles id={clientId} key={clientId}/> : null
}

function ClientFiles({ id }: {id:string}) {
  const path = '/merchants/me/clients/' + id
  const [offset,setOffset] = useState(0)
  const {data:client, error:loadError} = useDashboardQuery<Client>(path,{offset})
  const open = useQuickAdd()
  const confirm = useConfirm()
  const navigate = useNavigate()
  const [editing,setEditing] = useState(false)
  const [more,setMore] = useState(false)
  const [person,setPerson] = useState<Person>()
  const [giving,setGiving] = useState<Person | 'choose'>()
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [message,setMessage] = useState('')
  const [duplicate,setDuplicate] = useState<{id:string; name:string}>()

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = new FormData(event.currentTarget)
    setBusy(true); setError(''); setDuplicate(undefined)
    try {
      if (person) await api.put(path + '/people/' + person.id, {
        name:form.get('name'), active:form.get('active') === 'on',
        ...(client?.notes_allowed ? {note:form.get('note') || null} : {}),
      })
      else await api.patch(path, {name:form.get('name'), phone:form.get('phone')})
      setEditing(false); setPerson(undefined); setMessage('Saved.')
    } catch (failure) {
      setError(errorMessage(failure))
      if (isAxiosError(failure) && failure.response?.data?.error?.code === 'PHONE_EXISTS') {
        setDuplicate(failure.response.data.error.details)
      }
    } finally { setBusy(false) }
  }

  async function action(kind: 'delete'|'stop') {
    const wording = kind === 'stop' ? 'Stop booking and fee messages for this client?' : 'Remove this client’s details? Booking and payment records will stay.'
    if (busy || !(await confirm(wording)).confirmed) return
    setBusy(true); setError('')
    try {
      if (kind === 'stop') { await api.post(path+'/stop'); setMessage('Messages stopped.') }
      else { await api.delete(path); navigate('/dashboard/clients', { replace:true }) }
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }

  if (loadError && !client) return <p role="alert">{loadError}</p>
  if (!client) return <p role="status">Loading client…</p>
  const people = client.people.filter(item => item.active)
  return <div className="mx-auto max-w-4xl space-y-4">
    <section className="panel space-y-3"><h1 className="break-words text-2xl font-bold">{client.name}</h1>
      <p>{client.phone}</p><div className="flex flex-wrap gap-3">
        <button className="primary" onClick={() => open?.({ serviceId:'', client:{id:client.id, name:client.name, lastFour:client.phone.slice(-4), messagesOkay:client.message_allowed}, person:people.length === 1 ? people[0] : undefined, people })}>Book</button>
        <button className="secondary" onClick={() => setMore(true)}>More</button>
      </div>
    </section>
    {more && <Sheet title="Client actions" onClose={() => setMore(false)}><div className="grid gap-3">
      <a className="secondary" href={'tel:' + client.phone}>Call</a>
      <a className="secondary" target="_blank" rel="noreferrer" href={'https://wa.me/' + client.phone.replace(/\D/g,'')}>Chat</a>
      <button className="secondary" onClick={() => {setMore(false);setEditing(true);setPerson(undefined)}}>Edit name or phone</button>
    </div></Sheet>}
    {giving === 'choose' && <Sheet title="Who is the plan for?" onClose={() => setGiving(undefined)}><div className="grid gap-3 py-3">
      {people.map(item => <button className="secondary [overflow-wrap:anywhere]" key={item.id} onClick={() => setGiving(item)}>{item.name}</button>)}
    </div></Sheet>}
    {giving && giving !== 'choose' && <GivePlanSheet person={giving.id} name={giving.name} onClose={() => setGiving(undefined)}
      onSaved={plan => navigate('/dashboard/plans/' + plan)}/>}
    {(editing || person) && <form className="panel grid gap-3" onSubmit={event => void save(event)} key={person?.id ?? 'client'}>
      <h2>{person ? 'Person' : 'Edit client'}</h2><label>Name<input name="name" required maxLength={160} defaultValue={person?.name ?? client.name}/></label>
      {person ? <><label className="control-label"><input name="active" type="checkbox" defaultChecked={person.active}/> Active</label>
        {client.notes_allowed && <label>Note<textarea name="note" maxLength={500} defaultValue={person.note ?? ''}/></label>}</>
        : <label>Phone<input name="phone" type="tel" required defaultValue={client.phone}/></label>}
      <button className="primary" disabled={busy}>{busy?'Saving…':'Save'}</button>
      <button className="secondary" type="button" disabled={busy} onClick={() => {setEditing(false);setPerson(undefined);setDuplicate(undefined);setError('')}}>Cancel</button>
    </form>}
    {error && <p role="alert" className="text-red-700">{error} {duplicate && <Link className="underline" to={'/dashboard/clients/' + duplicate.id}>Open {duplicate.name}</Link>}</p>}
    <section className="panel"><h2>People</h2><ul>{client.people.map(item => <li key={item.id} className="border-b py-2">
      <button className="min-h-11 break-words text-left underline" onClick={() => {setPerson(item);setEditing(false)}}>{item.name}</button>
      {!item.active && <span className="ml-2 tag">Inactive</span>}{item.note && <p className="break-words">{item.note}</p>}
    </li>)}</ul><button className="secondary mt-3" onClick={() => {setEditing(false);setPerson({id:crypto.randomUUID(),name:'',active:true})}}>Add person</button></section>
    <section className="panel"><h2>Plans</h2>{client.plans.length ? <ul>{client.plans.map(plan => <li className="py-2" key={plan.id}>
      <Link className="underline" to={'/dashboard/plans/' + plan.id}>{plan.name}</Link>
      {plan.paid_till && <p>Paid till {displayDate(plan.paid_till)}</p>}
      {plan.sessions_left !== null && <p>{plan.sessions_left} sessions left</p>}
    </li>)}</ul> : <p>No plans yet.</p>}
      {people.length ? <button className="secondary mt-3" onClick={() => setGiving(people.length === 1 ? people[0] : 'choose')}>Give a plan</button>
        : <p>Add a person to give a plan.</p>}
      <h3 className="mt-4 font-bold">Next visit</h3><p>{client.next_visit ? displayDate(client.next_visit.date) : 'No next visit planned.'}</p></section>
    <section className="panel"><h2>Upcoming</h2><VisitList entries={client.upcoming}/></section>
    <section className="panel"><h2>Past visits</h2><VisitList entries={client.past}/><nav aria-label="Past visits pages" className="mt-3 flex gap-2">
      <button className="secondary" disabled={!offset} onClick={() => setOffset(offset-20)}>Previous</button>
      <button className="secondary" disabled={offset+20>=client.past_count} onClick={() => setOffset(offset+20)}>Next</button>
    </nav></section>
    <section className="panel"><h2>Money</h2><ul>{client.money.map((item,index)=><li className="py-2" key={index}>{displayDate(item.date)} · {kinds[item.kind]} · {rupees(item.amount)}</li>)}</ul>
      {!client.money.length && <p>No payments recorded.</p>}</section>
    <section className="panel space-y-3"><h2>Permissions</h2>
      <p>Bookings and fees: {client.message_allowed && client.permission_since ? 'Allowed from ' + displayDate(client.permission_since) : 'Off'}</p>
      <p>Offers: {client.offers_allowed && client.offers_since ? 'Allowed from ' + displayDate(client.offers_since) : 'Off'}</p>
      {client.stopped_at && <p>Messages stopped {displayDate(client.stopped_at)}.</p>}
      <button className="secondary" disabled={busy} onClick={() => void action('stop')}>Customer does not want messages</button>
      <button className="secondary block" disabled={busy} onClick={() => void action('delete')}>Remove client details</button>
    </section>
    {message && <p className="owner-save-status" role="status">{message}</p>}
  </div>
}
