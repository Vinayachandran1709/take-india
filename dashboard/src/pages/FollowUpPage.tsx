import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { MessageSheet } from '../components/MessageSheet'
import { Sheet } from '../components/Sheet'
import { api, errorMessage } from '../lib/api'
import { useConfirm } from '../lib/confirm'
import { useOnline } from '../lib/connection'
import { useQuickAdd } from '../lib/quick-add'
import type { MessageKind } from '../lib/types'
import { useDashboardQuery } from '../lib/useDashboardQuery'

const tabs = [
  ['messages','Messages','No messages to send.'], ['reminders','Reminders','No reminders for tomorrow.'],
  ['next-visits','Next visits','No next visits due.'], ['fees','Fees','No fees due.'],
  ['trials','Trials','No trials to follow up.'], ['not-seen','Not seen','No students missing for 7 days.'],
] as const
type Tab = typeof tabs[number][0]
type Item = { id: string; booking_id?: string; client_id: string; who: string; service_id?: string; staff_id?: string;
  phone: string; name: string; client_name: string; detail: string; kind: MessageKind; day?: string; opened_on?: string }
type View = { counts: Record<Tab, number>; items: Item[]; has_more?: boolean }
const shortDate = new Intl.DateTimeFormat('en-IN', {day:'numeric', month:'short', timeZone:'UTC'})

export function FollowUpPage() {
  const [query, setQuery] = useSearchParams()
  const tab = tabs.find(([name]) => name === query.get('tab'))?.[0] ?? 'messages'
  const [offset, setOffset] = useState(0)
  const [draft, setDraft] = useState<Item>()
  const [select, setSelected] = useState<Item>()
  const [more, setMore] = useState<Item>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const online = useOnline()
  const confirm = useConfirm()
  const add = useQuickAdd()
  const q = useDashboardQuery<View>('/merchants/me/follow-up', { tab, offset })
  const items = q.data?.items ?? []
  async function change(url: string, values: object, patch = false) {
    setBusy(true); setError('')
    try {
      if (patch) await api.patch('/merchants/me' + url, values)
      else await api.post('/merchants/me' + url, values)
      q.reload(); setSelected(undefined)
    } catch (error) { setError(errorMessage(error)) } finally { setBusy(false) }
  }
  function next(item: Item) {
    const index = items.findIndex(row => row.id === item.id)
    setDraft(items.slice(index + 1).find(row => !row.opened_on)); q.reload()
  }
  return <div className="mx-auto max-w-4xl space-y-4"><h1>Follow up</h1>
    <nav aria-label="Follow-up lists" className="flex flex-wrap gap-2">{tabs.map(([key, label]) =>
      <button key={key} className={tab === key ? 'primary' : 'secondary'} aria-pressed={tab === key} onClick={() => {
        setQuery({ tab: key }); setOffset(0); setError('')
      }}>{label} {q.data?.counts[key] ?? 0}</button>)}</nav>
    {(error || q.error) && <p className="text-red-700" role="alert">{error || q.error}</p>}
    {q.loading && <p role="status">Loading follow-up…</p>}
    {!items.length && !q.loading && !q.error && <p>{tabs.find(item => item[0] === tab)?.[2]}</p>}
    <ul className="space-y-3">{items.map(item => <li className="panel" key={item.id}>
      <h2>{item.name}</h2><p>{item.detail}{item.day && ' · ' + item.day}</p>
      {item.opened_on && <p>Opened on {shortDate.format(new Date(item.opened_on + 'T00:00:00Z'))}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        {tab !== 'not-seen' && <button className="primary" disabled={!online || busy} onClick={() => setDraft(item)}>Send</button>}
        {tab === 'messages' && <button className="secondary" disabled={!online || busy}
          onClick={() => void change('/message-tasks/' + item.id + '/status', { status: 'DISMISSED' })}>Not needed</button>}
        {tab === 'not-seen' && <a className="primary" href={'https://wa.me/' + item.phone.replace(/\D/g, '')}
          target="_blank" rel="noreferrer">Chat</a>}
        {!['messages','reminders'].includes(tab) && <button className="secondary"
          onClick={() => setMore(item)}>More</button>}
      </div></li>)}</ul>
    {(offset > 0 || q.data?.has_more) && <nav aria-label="Follow-up pages" className="flex justify-between">
      <button className="secondary" disabled={offset === 0} onClick={() => setOffset(offset - 30)}>Previous</button>
      <button className="secondary" disabled={!q.data?.has_more} onClick={() => setOffset(offset + 30)}>Next</button></nav>}
    {more && <Sheet title="More follow-up actions" onClose={() => setMore(undefined)}>
      <div className="grid gap-2 py-3">
        {tab === 'next-visits' && <><button className="secondary" disabled={!online || !more.service_id} onClick={() => {
          setMore(undefined)
          if (more.service_id) add?.({ client: { id: more.client_id, name: more.client_name, lastFour: more.phone.slice(-4), messagesOkay: false },
            person: { id: more.who, name: more.name }, serviceId: more.service_id, staffId: more.staff_id, day: more.day })
        }}>Book now</button>
          <button className="secondary" disabled={!online || busy} onClick={() => { setMore(undefined); setSelected(more) }}>Change date</button>
          <button className="secondary" disabled={!online || busy} onClick={async () => {
            setMore(undefined)
            if ((await confirm('Close this next visit?')).confirmed) await change('/next-visits/' + more.id, { close: true }, true)
          }}>Close</button></>}
        {tab === 'fees' && <><Link className="secondary" to={'/dashboard/plans/' + more.id + '?payment=1'}>Payment received</Link>
          <Link className="secondary" to={'/dashboard/plans/' + more.id}>Open</Link></>}
        {tab === 'trials' && <><Link className="secondary" to={'/dashboard/plans?give=' + more.who}>Give a plan</Link>
          <button className="secondary" disabled={!online || busy} onClick={() => { setMore(undefined); void change('/trials/' + more.id + '/close', {}) }}>Not interested</button></>}
        {tab === 'not-seen' && <><a className="secondary" href={'tel:' + more.phone}>Call</a>
          <Link className="secondary" to={'/dashboard/clients/' + more.client_id}>Open</Link></>}
      </div>
    </Sheet>}
    {draft && <MessageSheet key={draft.id} id={draft.booking_id ?? draft.id} kind={draft.kind} name={draft.name}
      phone={draft.phone} plan={!draft.booking_id} onAdvance={() => next(draft)} onClose={() => {setDraft(undefined); q.reload()}}
      onTaskChanged={q.reload}/>}
    {select && <Sheet title="Change next visit date" onClose={() => setSelected(undefined)}>
      <form className="grid gap-3 py-3" onSubmit={(event: FormEvent<HTMLFormElement>) => {
        event.preventDefault(); void change('/next-visits/' + select.id, { due_on: new FormData(event.currentTarget).get('date') }, true)
      }}><label>New date<input name="date" type="date" required defaultValue={select.day}/></label>
        <button className="primary" disabled={busy}>Save</button></form></Sheet>}
  </div>
}
