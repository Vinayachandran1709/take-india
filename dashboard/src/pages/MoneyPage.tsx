import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { api, errorMessage } from '../lib/api'
import { rupees } from '../lib/money'
import { useSession } from '../lib/session'
import { useDashboardQuery } from '../lib/useDashboardQuery'

type Day = { methods: Record<string, string>; people: { name: string; visits: number; amount: string }[]; notice: string }
type Month = { current: Record<string, string | number>; last_month: Record<string, string | number>; notice: string }
const methods = { UPI:'UPI', CASH:'Cash', CARD:'Card', OTHER:'Other' }
const metrics = [
  ['received','Received in total'], ['bookings_received','From bookings'], ['plans_received','From plans'],
  ['refunds','Refunds'], ['fees_due','Fees due now'], ['store_bookings','Bookings from the store'],
  ['owner_bookings','Bookings added by you'], ['returning_clients','Clients who came back'],
  ['next_bookings','Next visits booked'], ['no_shows','Visits where nobody came'],
] as const

export function MoneyPage() {
  const { merchant } = useSession()
  const [params, setParams] = useSearchParams()
  const today = new Intl.DateTimeFormat('en-CA',{timeZone:merchant?.timezone,year:'numeric',month:'2-digit',day:'2-digit'}).format()
  const [tab, setTab] = useState(params.has('month') ? 'month' : 'day')
  const [day, setDay] = useState(today)
  const month = params.get('month') ?? today.slice(0,7)
  const daily = useDashboardQuery<Day>('/merchants/me/money/day', {date:day}, tab === 'day' && !!day)
  const monthly = useDashboardQuery<Month>('/merchants/me/money/month', {month}, tab === 'month' && !!month)
  const active = tab === 'month' ? monthly : daily
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function download() {
    if (busy) return
    setBusy(true); setError('')
    try {
      const { data } = await api.get<Blob>('/merchants/me/money/month.csv', { params:{month}, responseType:'blob' })
      const url = URL.createObjectURL(data)
      const link = document.createElement('a')
      link.href = url; link.download = 'money-' + month + '.csv'; link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }

  function formatted(value: number | string) { return typeof value === 'string' ? rupees(value) : value }

  return <div className="mx-auto max-w-4xl space-y-4"><h1 className="text-2xl font-bold">Money</h1>
    <div className="grid grid-cols-2 gap-2" aria-label="Report period">
      <button className={tab === 'day' ? 'primary' : 'secondary'} aria-pressed={tab === 'day'} onClick={() => setTab('day')}>Day</button>
      <button className={tab === 'month' ? 'primary' : 'secondary'} aria-pressed={tab === 'month'} onClick={() => setTab('month')}>Month</button>
    </div>
    {tab === 'day' ? <label>Date<input type="date" value={day} onChange={event => setDay(event.target.value)}/></label>
      : <label>Month<input type="month" value={month} onChange={event => setParams(event.target.value ? {month:event.target.value} : {}, {replace:true})}/></label>}
    {active.loading && <p role="status">Loading money…</p>}
    {(active.error || error) && <p role="alert" className="text-red-700">{active.error || error}</p>}
    {tab === 'day' && daily.data && <>
      <section className="panel"><h2>Received by method</h2><dl>
        {Object.entries(methods).map(([key,name]) => <div key={key} className="flex justify-between gap-2 py-2"><dt>{name}</dt><dd>{rupees(daily.data?.methods[key] ?? '0')}</dd></div>)}
      </dl></section>
      <section className="panel"><h2>By person</h2><ul className="divide-y">
        {daily.data.people.map((row,index) => <li key={index} className="flex flex-wrap justify-between gap-2 py-3">
          <strong className="min-w-0 break-words">{row.name}</strong><span>{row.visits} done · {rupees(row.amount)}</span>
        </li>)}
      </ul></section>
    </>}
    {tab === 'month' && monthly.data && <section className="panel space-y-3">
      <dl>{metrics.map(([key,label]) => <div key={key} className="flex flex-wrap items-baseline justify-between gap-1 border-b py-2">
        <dt>{label}</dt><dd className="text-right">{formatted(monthly.data!.current[key])}{key !== 'fees_due' &&
          <span className="text-sm">, last month {formatted(monthly.data!.last_month[key])}</span>}</dd>
      </div>)}</dl>
      <button className="primary w-full" disabled={busy} onClick={() => void download()}>{busy ? 'Preparing…' : 'Download CSV'}</button>
    </section>}
    {active.data && <p className="text-sm">{active.data.notice}</p>}
  </div>
}
