import { useState, type FormEvent } from 'react'
import axios from 'axios'
import { api, errorMessage, type ApiError } from '../lib/api'
import { useConfirm } from '../lib/confirm'
import { useSession } from '../lib/session'
import { displayTime } from '../lib/time'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import { Sheet } from './Sheet'

type Offer = { id: string; name: string; kind: string; price: string; is_active: boolean;
  services: { id: string; title: string }[] }
type Batch = { id: string; day_of_week: number; start_time: string; staff_member_id: string | null; is_active: boolean;
  end_time?: string; one_off_date?: string | null }
const dayLabels = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

function PlanBatchChoices({ service }: { service: { id: string; title: string } }) {
  const { merchant } = useSession()
  const q = useDashboardQuery<Batch[]>(merchant?.settings_pin_set ? '/merchants/me/quick-services/' + service.id + '/batches' : '/services/' + service.id + '/batch-schedules')
  const groups = new Map<string, Batch[]>()
  for (const item of q.data ?? []) {
    if (!item.is_active || item.one_off_date) continue
    const group = [item.start_time, item.end_time, item.staff_member_id].join('/')
    groups.set(group, [...(groups.get(group) ?? []), item])
  }
  const [picked, setPicked] = useState<string[]>([])
  if (groups.size === 0) return null
  return <fieldset className="grid gap-2"><legend>{service.title}</legend>{[...groups].map(([key, rows]) =>
    <div key={key}><label><input type="checkbox" checked={rows.every(row => picked.includes(row.id))} onChange={event => {
      const ids = rows.map(row => row.id)
      setPicked(current => event.target.checked ? [...new Set([...current, ...ids])] : current.filter(id => !ids.includes(id)))
    }}/> {rows.map(row => dayLabels[row.day_of_week]).join(', ')} · {displayTime(rows[0].start_time)}</label>
      <div className="flex flex-wrap gap-2 pl-4">{rows.map(row => <label key={row.id}><input name="batch" type="checkbox"
        value={row.id} checked={picked.includes(row.id)} onChange={event => setPicked(current => event.target.checked
          ? [...current, row.id] : current.filter(id => id !== row.id))}/> {dayLabels[row.day_of_week]}</label>)}</div></div>)}</fieldset>
}

export function GivePlanSheet({ person, name, onClose, onSaved }: {
  person: string; name?: string; onClose: () => void; onSaved: (id: string) => void
}) {
  const { merchant } = useSession()
  const offers = useDashboardQuery<Offer[]>(merchant?.settings_pin_set ? '/merchants/me/quick-plan-offers' : '/merchants/me/plan-offers')
  const confirm = useConfirm()
  const [offer, setOffer] = useState('')
  const [paid, setPaid] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [requestId] = useState(() => crypto.randomUUID())
  const value = offers.data?.find(item => item.id === offer)
  const today = new Intl.DateTimeFormat('en-CA', {timeZone: merchant?.timezone, year:'numeric',month:'2-digit',day:'2-digit'}).format()
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    setBusy(true); setError('')
    try {
      const payload = {
        offer_id: offer, person_id: person, request_id: requestId, starts_on: values.get('start'),
        batch_ids: values.getAll('batch'), payment: paid ? { amount: values.get('amount'), method: values.get('method') } : null,
      }
      const path = '/merchants/me/plans'
      try { onSaved((await api.post<{id: string}>(path, payload)).data.id) }
      catch (error) {
        if (!axios.isAxiosError<ApiError>(error) || error.response?.data?.error?.code !== 'BATCH_FULL') throw error
        if (!(await confirm(errorMessage(error))).confirmed) return
        onSaved((await api.post<{id: string}>(path, {...payload, over_capacity: true})).data.id)
      }
    } catch (error) { setError(errorMessage(error)) } finally { setBusy(false) }
  }
  return <Sheet title={name ? 'Give a plan to ' + name : 'Give a plan'} onClose={onClose}>
    <form onSubmit={event => void save(event)} className="grid gap-3 py-3">
      <label>Plan<select required value={offer} onChange={event => setOffer(event.target.value)}><option value="">Choose a plan</option>
        {offers.data?.filter(item => item.is_active).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      {offers.data && !offers.data.some(item => item.is_active) && <p>Add a plan you sell in Plans first.</p>}
      <label>Start date<input type="date" name="start" defaultValue={today} required/></label>
      {value?.kind === 'MONTHLY' && value.services.map(service => <PlanBatchChoices service={service} key={service.id}/>)}
      <label><input type="checkbox" checked={paid} onChange={event => setPaid(event.target.checked)}/> Payment received</label>
      {!paid && <p>Not paid yet</p>}
      {paid && <><label>Amount<input type="number" name="amount" min="0.01" step="0.01" required defaultValue={value?.price}/></label>
        <label>Method<select name="method"><option>UPI</option><option value="CASH">Cash</option><option value="CARD">Card</option><option value="OTHER">Other</option></select></label></>}
      {(error || offers.error) && <p role="alert">{error || offers.error}</p>}<button className="primary" disabled={!offer || busy}>Save</button>
    </form></Sheet>
}
