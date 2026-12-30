import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import axios from 'axios'
import { api, errorMessage, type ApiError } from '../lib/api'
import { useConfirm } from '../lib/confirm'
import { rupees } from '../lib/money'
import { useSession } from '../lib/session'
import { displayDate, displayTime, paymentMethod, planStatus } from '../lib/time'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import type { Service } from '../lib/types'
import { GivePlanSheet } from '../components/GivePlanSheet'
import { MessageSheet, PLAN_NO_MESSAGE } from '../components/MessageSheet'
import { Sheet } from '../components/Sheet'

type Offer = { id: string; name: string; kind: 'MONTHLY' | 'SESSIONS'; price: string; months?: number;
  sessions?: number; valid_days?: number; no_show_counts: boolean; show_on_store: boolean; is_active: boolean;
  services: { id: string; title: string }[] }
type Summary = { id: string; person: string; name: string; status: string; price: string; paid_till?: string }
type PlanBatch = { id:string; service:string; day:number; time:string; teacher?:string; active:boolean;
  group:string; end_time:string;
  dates:{from:string; to:string|null}[] }
type OwnedPlan = Summary & { kind: Offer['kind']; ends_on?: string; sessions_left?: number; free_to_book?: number;
  covers_till?: string; due?: { id: string; status: string; amount: string; reference: string };
  batch_choices?: PlanBatch[];
  entries: { id: string; amount: string; method: string; received_on: string; can_void: boolean }[];
  bookings: { id: string; date: string; at: string; service: string }[] }

export function PlansPage() {
  const [query, setQuery] = useSearchParams()
  const give = query.get('give')
  const navigate = useNavigate()
  const offers = useDashboardQuery<Offer[]>('/merchants/me/plan-offers')
  const [search, setSearch] = useState('')
  const [editing, setEditing] = useState<Offer | true>()
  return <div className="mx-auto max-w-4xl space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-2"><h1>Plans</h1>
      <button className="primary" onClick={() => setEditing(true)}>Add plan</button></div>
    <section className="panel"><h2>Plans you sell</h2><p className="mb-3">Beginner yoga, monthly · 10 classes · 6 laser sessions</p>
      {offers.error && <p role="alert">{offers.error}</p>}
      {offers.data?.map(offer => <div className="flex flex-wrap items-center justify-between gap-2 border-t py-3" key={offer.id}>
        <div><p className="font-bold">{offer.name} · {rupees(offer.price)}</p>
          <p>{offer.kind === 'MONTHLY' ? offer.months + ' month(s)' : offer.sessions + ' sessions'} · {offer.is_active && offer.show_on_store ? 'On the store' : 'Hidden'}</p></div>
        <button className="secondary" onClick={() => setEditing(offer)}>Edit</button></div>)}</section>
    <section className="panel"><h2>Client plans</h2>
      <form className="mb-3 mt-2 flex flex-wrap items-end gap-2" role="search" onSubmit={event => {
        event.preventDefault(); setSearch(String(new FormData(event.currentTarget).get('search')).trim())
      }}><label className="min-w-0 flex-1">Name, phone or plan<input name="search" type="search" maxLength={120}/></label>
        <button className="secondary">Search</button></form>
      <ClientPlans key={search} search={search} offset={0}/></section>
    {give && <GivePlanSheet person={give} onClose={() => setQuery({})}
      onSaved={id => navigate('/dashboard/plans/' + id)}/>}
    {editing && <OfferSheet offer={editing === true ? undefined : editing}
      onClose={() => setEditing(undefined)} onSaved={() => { offers.reload(); setEditing(undefined) }}/>}</div>
}

const PLANS_AT_ONCE = 50

/** One part of the list. A full part offers the next one. */
function ClientPlans({ search, offset }: { search: string; offset: number }) {
  const plans = useDashboardQuery<Summary[]>('/merchants/me/plans', { search, offset })
  const [more, setMore] = useState(false)
  if (!plans.data) return <p role={plans.error ? 'alert' : 'status'}>{plans.error || 'Loading plans…'}</p>
  if (!plans.data.length) return offset ? null : <p>{search ? 'No plans match your search.' : 'No client plans yet.'}</p>
  return <>
    {plans.data.map(plan => <Link className="owner-more-row [overflow-wrap:anywhere]" key={plan.id} to={'/dashboard/plans/' + plan.id}>
      {plan.person} · {plan.name} · {planStatus(plan.status)}</Link>)}
    {plans.data.length === PLANS_AT_ONCE && (more ? <ClientPlans search={search} offset={offset + PLANS_AT_ONCE}/>
      : <button className="secondary mt-3 w-full" onClick={() => setMore(true)}>Show more plans</button>)}
  </>
}

function OfferSheet({ offer, onClose, onSaved }: { offer?: Offer; onClose: () => void; onSaved: () => void }) {
  const services = useDashboardQuery<Service[]>('/services')
  const [kind, setKind] = useState<Offer['kind']>(offer?.kind ?? 'MONTHLY')
  const [requestId] = useState(() => crypto.randomUUID())
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    const values = new FormData(event.currentTarget)
    const payload = { name: values.get('name'), price: values.get('price'), kind,
      months: kind === 'MONTHLY' ? Number(values.get('months')) : null,
      sessions: kind === 'SESSIONS' ? Number(values.get('sessions')) : null,
      valid_days: kind === 'SESSIONS' ? Number(values.get('valid')) : null,
      no_show_counts: kind === 'SESSIONS' && values.has('no_show'), show_on_store: values.has('show'),
      is_active: values.has('active'), service_ids: values.getAll('services') }
    try {
      if (offer) await api.put('/merchants/me/plan-offers/' + offer.id, payload)
      else await api.post('/merchants/me/plan-offers', {...payload, request_id:requestId})
      onSaved()
    } catch (error) { setError(errorMessage(error)) } finally { setBusy(false) }
  }
  return <Sheet title={offer ? 'Edit plan' : 'Add plan'} onClose={onClose}><form className="grid gap-3 py-3" onSubmit={event => void save(event)}>
    <label>Name<input name="name" defaultValue={offer?.name} required minLength={2} maxLength={120}/></label>
    <label>Type<select value={kind} onChange={event => setKind(event.target.value as Offer['kind'])}>
      <option value="MONTHLY">Monthly</option><option value="SESSIONS">Sessions</option></select></label>
    <label>Price<input name="price" type="number" min="0.01" step="0.01" defaultValue={offer?.price} required/></label>
    {kind === 'MONTHLY' ? <label>Months<select name="months" defaultValue={offer?.months ?? 1}>
      {[1,3,6,12].map(month => <option key={month}>{month}</option>)}</select></label> : <>
      <label>Number of sessions<input name="sessions" type="number" min={1} max={200} required defaultValue={offer?.sessions}/></label>
      <label>Valid for (days)<input name="valid" type="number" min={1} max={730} required defaultValue={offer?.valid_days}/></label>
      <label><input type="checkbox" name="no_show" defaultChecked={offer?.no_show_counts}/> Count the session if they don't come</label></>}
    <fieldset className="grid gap-2"><legend>Services covered</legend>{services.data?.filter(service => service.is_active).map(service =>
      <label key={service.id}><input type="checkbox" name="services" value={service.id}
        defaultChecked={offer?.services.some(item => item.id === service.id)}/> {service.title}</label>)}</fieldset>
    <label><input type="checkbox" name="show" defaultChecked={offer?.show_on_store ?? true}/> Show on my store</label>
    <label><input type="checkbox" name="active" defaultChecked={offer?.is_active ?? true}/> Active</label>
    {error && <p role="alert" className="text-red-700">{error}</p>}<button className="primary" disabled={busy}>Save</button>
  </form></Sheet>
}

export function PlanPage() {
  const { planId } = useParams()
  const [query] = useSearchParams()
  const [send, setSend] = useState(false)
  const [notice, setNotice] = useState('')
  const [more, setMore] = useState(false)
  const [move, setMove] = useState(false)
  const plan = useDashboardQuery<OwnedPlan>('/merchants/me/plans/' + planId, undefined, Boolean(planId))
  const [mode, setMode] = useState<'PAY' | 'SESSIONS' | 'END' | undefined>(() => query.get('payment') === '1' ? 'PAY' : undefined)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [link, setLink] = useState('')
  const [lastDay, setLastDay] = useState('')
  const [adjustmentId, setAdjustmentId] = useState(() => crypto.randomUUID())
  const [paymentId, setPaymentId] = useState(() => crypto.randomUUID())
  const confirm = useConfirm()
  const data = plan.data
  const base = '/merchants/me/plans/' + planId
  if (!data) return <p role={plan.error ? 'alert' : 'status'}>{plan.error || 'Loading plan…'}</p>
  async function post(path: string, payload: object) {
    setBusy(true); setError(''); setNotice('')
    try {
      const submitChange = (body: object) => api.post<{can_prepare_message?: boolean}>(base + path, body)
      let receipt
      try { receipt = await submitChange(payload) }
      catch (error) {
        if (path !== '/decision' || !axios.isAxiosError<ApiError>(error) ||
          error.response?.data?.error?.code !== 'BATCH_FULL') throw error
        if (!(await confirm(errorMessage(error))).confirmed) return
        receipt = await submitChange({...payload, over_capacity: true})
      }
      if (receipt.data.can_prepare_message === true) setSend(true)
      if (receipt.data.can_prepare_message === false) setNotice(PLAN_NO_MESSAGE)
      plan.reload(); setMode(undefined)
    } catch (error) { setError(errorMessage(error)) } finally { setBusy(false) }
  }
  async function copyLink() {
    setBusy(true); setError('')
    try {
      const { data } = await api.post<{url: string}>(base + '/link'); setLink(data.url)
      await navigator.clipboard.writeText(data.url)
    } catch (error) { setError(errorMessage(error)) } finally { setBusy(false) }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    if (mode === 'PAY') void post('/decision', { action: 'RECEIVED', due_id: data?.due?.status === 'CLAIMED' ? data.due.id : undefined,
      payment: { amount: values.get('amount'),
      method: values.get('method'), covers_till: values.get('covers_till') || null, request_id: values.get('request_id') } })
    if (mode === 'SESSIONS') void post('/sessions', {
      reason: values.get('reason'), change: Number(values.get('change')), request_id: adjustmentId,
    })
    if (mode === 'END') {
      const affected = data?.bookings.filter(booking => booking.date > lastDay) ?? []
      void post('/end', { last_day: lastDay, keep: affected.filter(booking => values.get(booking.id) === 'KEEP').map(booking => booking.id),
        cancel: affected.filter(booking => values.get(booking.id) === 'CANCEL').map(booking => booking.id) })
    }
  }
  return <div className="mx-auto max-w-3xl space-y-4"><Link to="/dashboard/plans">All plans</Link>
    {notice && <p role="status" className="owner-save-status">{notice}</p>}
    <section className="panel"><h1>{data.name}</h1><p>{data.person} · {planStatus(data.status)}</p>
      <p>{data.kind === 'MONTHLY' ? data.paid_till ? 'Paid till ' + displayDate(data.paid_till) : 'No fee recorded yet'
        : data.sessions_left + ' sessions left · ' + data.free_to_book + ' free to book'}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {['ACTIVE','REQUESTED'].includes(data.status) && <button className="primary" onClick={() => { setPaymentId(crypto.randomUUID()); setMode('PAY') }}>Payment received</button>}
        <button className="secondary" disabled={busy} onClick={() => setMore(true)}>More</button></div>
      {link && <label>Private plan link<input readOnly value={link}/></label>}</section>
    {(data.status === 'REQUESTED' || data.due?.status === 'CLAIMED') && <section className="panel">
      <h2>{data.due?.status === 'CLAIMED' ? 'Payment to check' : 'New plan request'}</h2>
      {data.due?.status === 'CLAIMED' ? <><p>Check your bank or UPI app first. {rupees(data.due.amount)}</p>
        <button className="primary" disabled={busy} onClick={() => { setPaymentId(crypto.randomUUID()); setMode('PAY') }}>Received</button>
        <button className="secondary" disabled={busy} onClick={() => void post('/decision',{action:'NOT_RECEIVED',due_id:data.due?.id})}>Not received</button></> : <>
        <button className="secondary" disabled={busy} onClick={() => void post('/decision',{action:'ACTIVATE'})}>Accept without payment</button>
        <button className="secondary" disabled={busy} onClick={() => void post('/decision',{action:'DECLINE'})}>Decline</button></>}</section>}
    {data.batch_choices?.length ? <section className="panel">
      <h2>Classes</h2><button className="secondary" disabled={busy} onClick={() => setMove(true)}>Move to another batch</button>
    </section> : null}
    {move && <MoveStudentSheet batches={data.batch_choices ?? []} path={base}
      onClose={() => setMove(false)} onSaved={() => {setMove(false); plan.reload()}}/>}
    <section className="panel"><h2>Payment history</h2>{data.entries.map(entry => <div className="my-2 flex flex-wrap items-center gap-3" key={entry.id}>
      <p>{displayDate(entry.received_on)} · {rupees(entry.amount)} · {paymentMethod(entry.method)}</p>{entry.can_void && <button className="secondary" disabled={busy}
        onClick={async () => { if ((await confirm('Mark this payment as entered by mistake?')).confirmed) await post('/money/' + entry.id + '/void', {}) }}>Entered by mistake</button>}</div>)}</section>
    {more && <Sheet title="More plan actions" onClose={() => setMore(false)}><div className="grid gap-2 py-3">
      {data.status === 'ACTIVE' && data.kind === 'SESSIONS' && <button className="secondary"
        onClick={() => { setMore(false); setAdjustmentId(crypto.randomUUID()); setMode('SESSIONS') }}>Add or take back a session</button>}
      {data.status === 'ACTIVE' && <button className="secondary" onClick={() => { setMore(false); setMode('END') }}>End plan</button>}
      <button className="secondary" disabled={busy} onClick={() => { setMore(false); void copyLink() }}>Copy private plan link</button>
      {data.status === 'ACTIVE' && <button className="secondary"
        onClick={() => { setMore(false); setSend(true) }}>Send plan details</button>}
    </div></Sheet>}
    {send && <MessageSheet plan name={data.person} id={data.id} kind="PLAN_READY"
      onClose={() => setSend(false)} onTaskChanged={() => undefined}/>}
    {error && !mode && <p role="alert">{error}</p>}
    {mode && <Sheet title={mode === 'PAY' ? 'Payment received' : mode === 'END' ? 'End plan' : 'Adjust sessions'} onClose={() => setMode(undefined)}>
      <form className="grid gap-3 py-3" onSubmit={submit}>
        {mode === 'PAY' && <><input type="hidden" name="request_id" value={data.due?.id ?? paymentId}/>
          <p>Check your bank or UPI app first.</p>
          <label>Amount<input type="number" min="0.01" step="0.01" name="amount" defaultValue={data.due?.amount ?? data.price} required/></label>
          <label>Method<select name="method"><option>UPI</option><option value="CASH">Cash</option><option value="CARD">Card</option><option value="OTHER">Other</option></select></label>
          {data.kind === 'MONTHLY' && <label>Covers till<input type="date" name="covers_till" defaultValue={data.covers_till}/></label>}</>}
        {mode === 'SESSIONS' && <><label>Change<select name="change"><option value="1">Add one session</option><option value="-1">Take back one session</option></select></label>
          <label>Reason<input name="reason" minLength={2} maxLength={120} required/></label></>}
        {mode === 'END' && <><label>Last day<input type="date" required value={lastDay} onChange={event => setLastDay(event.target.value)}/></label>
          {lastDay && data.bookings.filter(booking => booking.date > lastDay).map(booking => <label key={booking.id}>{displayDate(booking.date)} · {booking.service}
            <select name={booking.id} required><option value="">Choose what to do</option><option value="KEEP">Keep visit</option>
              <option value="CANCEL">Cancel visit</option></select></label>)}</>}
        {error && <p role="alert">{error}</p>}<button className="primary" disabled={busy}>Save</button>
      </form></Sheet>}</div>
}

const weekdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
function MoveClassGroups({ batches, field }: { batches: PlanBatch[]; field: 'old' | 'new' }) {
  const groups = new Map<string, PlanBatch[]>()
  for (const batch of batches) {
    const days = groups.get(batch.group) ?? []
    days.push(batch)
    groups.set(batch.group, days)
  }
  return <>{[...groups].map(([key, days]) => <div key={key} className="grid gap-1 rounded-xl border p-2">
    <p className="font-semibold">{days[0].service} · {days.map(batch => weekdays[batch.day]).join(', ')}
      {' · ' + displayTime(days[0].time) + '–' + displayTime(days[0].end_time)}
      {days[0].teacher && ' · ' + days[0].teacher}</p>
    {days.map(item => <label key={item.id} className="control-label">
      <input type="checkbox" name={field} value={item.id}/> {weekdays[item.day]} · {displayTime(item.time)}
    </label>)}
  </div>)}</>
}

function MoveStudentSheet({ batches, path, onClose, onSaved }: {
  batches: PlanBatch[]; path: string; onClose: () => void; onSaved: () => void
}) {
  const { merchant } = useSession()
  const today = new Intl.DateTimeFormat('en-CA', {
    timeZone: merchant?.timezone, year: 'numeric', month: '2-digit', day: '2-digit',
  }).format()
  const [from, setFrom] = useState(today)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const current = batches.filter(item => item.dates.some(date => !date.to || date.to >= from))
  const target = batches.filter(item => item.active && !current.includes(item))

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const fields = new FormData(event.currentTarget)
    const old = fields.getAll('old')
    const next = fields.getAll('new')
    if (!old.length || !next.length) {
      setError('Choose the current and new class times.')
      return
    }
    setBusy(true); setError('')
    try {
      await api.post(path + '/move-student', {from_date: from, old_batch_ids: old, batch_ids: next})
      onSaved()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <Sheet title="Move to another batch" onClose={onClose}>
    <form className="grid gap-4 py-3" onSubmit={save}>
      <label>Move from this date<input type="date" min={today} value={from} required
        onChange={event => setFrom(event.target.value)}/></label>
      <fieldset key={'current-' + from} className="grid gap-2"><legend>Current class times</legend>
        <MoveClassGroups batches={current} field="old"/>
        {!current.length && <p>No current class times on or after this date.</p>}
      </fieldset>
      <fieldset key={'target-' + from} className="grid gap-2"><legend>New class times</legend>
        <MoveClassGroups batches={target} field="new"/>
        {!target.length && <p>No other class times are available.</p>}
      </fieldset>
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={busy || !current.length || !target.length}>
        {busy ? 'Saving…' : 'Save'}
      </button>
    </form>
  </Sheet>
}
