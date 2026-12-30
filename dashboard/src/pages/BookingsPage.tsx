import { ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'

import { BookingCard } from '../components/BookingCard'
import { DayTimeline, type OwnerDay } from '../components/DayTimeline'
import { businessWords } from '../lib/business-types'
import { bookingStatusLabels } from '../lib/booking-labels'
import { useQuickAdd } from '../lib/quick-add'
import { useSession } from '../lib/session'
import type { OwnerBookingPage } from '../lib/types'
import { useBookingCardActions } from '../lib/useBookingCardActions'
import { useDashboardQuery } from '../lib/useDashboardQuery'

const statuses = Object.keys(bookingStatusLabels)
const utc = (date: string) => new Date(date + 'T00:00:00Z')
const iso = (date: Date) => date.toISOString().slice(0, 10)
function shift(date: string, days: number) {
  const value = utc(date)
  value.setUTCDate(value.getUTCDate() + days)
  return iso(value)
}
function someDate(timezone?: string) {
  const pieces = new Intl.DateTimeFormat('en-US', {timeZone: timezone, year:'numeric', month:'2-digit', day:'2-digit'}).formatToParts()
  return ['year','month','day'].map(part => pieces.find(p => p.type === part)?.value ?? '').join('-')
}
function weekStart(date: string) {
  return shift(date, -((utc(date).getUTCDay() + 6) % 7))
}

type CalendarDay = { date: string; visits: number; closed: boolean }
type Calendar = { today: string; days: CalendarDay[] }

function CalendarGrid({ days, selected, choose, month = false }: {
  days: CalendarDay[]; selected: string; choose: (day: string) => void; month?: boolean
}) {
  return <ol className="grid grid-cols-7 gap-1">
    {days.map(day => {
      const date = utc(day.date)
      const readable = new Intl.DateTimeFormat('en-IN', { dateStyle:'full', timeZone:'UTC' }).format(date)
      const label = new Intl.DateTimeFormat('en-IN', {weekday:'short', timeZone:'UTC'}).format(date)
      return <li key={day.date}><button type="button" aria-pressed={day.date === selected}
        className={'grid min-h-11 w-full place-items-center rounded-lg border border-[#dce4df] p-1 ' +
          (day.date === selected ? 'bg-[#176848] text-white' : day.closed ? 'bg-[#eaecea]' : 'bg-white')}
        aria-label={readable + ', ' + day.visits + ' visits' + (day.closed ? ', closed' : '')}
        onClick={() => choose(day.date)}>
        {!month && <span className="text-[13px]">{label}</span>}
        <span className="font-bold">{date.getUTCDate()}</span>
        <span className="text-[13px]">{day.visits}</span>
        {day.closed && <span className="max-w-full text-[13px] [overflow-wrap:anywhere]">Closed</span>}
      </button></li>
    })}
  </ol>
}

const dayFormat = new Intl.DateTimeFormat('en-IN', {dateStyle:'full',timeZone:'UTC'})
const monthFormat = new Intl.DateTimeFormat('en-IN',{month:'long',year:'numeric',timeZone:'UTC'})

export function BookingsPage() {
  const { merchant } = useSession()
  const words = businessWords(merchant?.business_vertical)
  const quickAdd = useQuickAdd()
  const [params] = useSearchParams()
  const initialDate = params.get('date')
  const filterStatus = params.get('status')
  const review = params.has('review')
  const [futureStaff, setFutureStaff] = useState(params.get('future_staff') ?? '')
  const [day, setDay] = useState(initialDate ?? '')
  const [month, setMonth] = useState(false)
  const [filter, setFilter] = useState(review || !!filterStatus || !!futureStaff)
  const [period, setPeriod] = useState('all')
  const [status, setStatus] = useState(review ? 'PAYMENT_UNDER_REVIEW' : filterStatus ?? '')
  const [searchDate, setSearchDate] = useState(initialDate)
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [needsVerification, setNeedsVerification] = useState(false)
  const [refundOnly, setRefundOnly] = useState(false)
  const [offset, setOffset] = useState(0)
  const [base, setBase] = useState('')
  const bootstrap = useDashboardQuery<Calendar>('/merchants/me/calendar')
  const today = bootstrap.data?.today ?? someDate(merchant?.timezone)
  const selected = day || today
  const date = utc(base || selected)
  const monthStart = iso(new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), 1)))
  const first = month ? weekStart(monthStart) : weekStart(base || selected)
  const calendar = useDashboardQuery<Calendar>('/merchants/me/calendar', { from:first, to:shift(first,month ? 41 : 6) })
  const axis = calendar.data?.days ?? Array.from({length: month ? 42 : 7}, (_,i) =>
    ({date:shift(first, i), visits:0,closed:false}))
  const daily = useDashboardQuery<OwnerDay>('/merchants/me/today', {
    date: selected, calendar_day: true, offset,
  }, !filter && !!bootstrap.data)
  const { data: page, loading, error: queryError, reload } = useDashboardQuery<OwnerBookingPage>('/merchants/me/bookings',
    { period, date: searchDate || undefined, booking_status: status || undefined, search: query,
      offset, limit: 25, needs_verification: needsVerification, refund_due: refundOnly,
      future_staff_id: futureStaff || undefined },
    filter && !!bootstrap.data)
  const actions = useBookingCardActions(reload)
  const error = actions.error || queryError || calendar.error || bootstrap.error

  function choose(value: string) {
    setDay(value)
    setBase('')
    setFilter(false)
    setOffset(0)
  }
  function move(delta: number) {
    if (!month) {setBase(shift(first, delta * 7)); return}
    setBase(iso(new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth()+delta, 1))))
  }
  function find(event: FormEvent) {
    event.preventDefault()
    setOffset(0)
    setQuery(search.trim())
  }
  const calendarPanel = <div>
    <div className="mb-3 flex items-center justify-between gap-2">
      <button className="secondary min-w-11" aria-label={month ? 'Previous month' : 'Previous week'} onClick={() => move(-1)}><ChevronLeft size={18}/></button>
      <button className="secondary grow" onClick={() => { setMonth(!month); setBase('') }}>
        {month ? monthFormat.format(date) + ' · Week' : 'Open month'}
      </button>
      <button className="secondary min-w-11" aria-label={month ? 'Next month' : 'Next week'} onClick={() => move(1)}><ChevronRight size={18}/></button>
    </div>
    <CalendarGrid days={axis} selected={selected} choose={choose} month={month}/>
  </div>

  return <div className="mx-auto max-w-6xl">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-3xl font-bold">{words.bookings}</h1>
      <button type="button" className="secondary" onClick={() => { setFilter(value => !value); setOffset(0) }}>
        <Search size={18}/> {filter ? 'Day view' : 'Search'}
      </button>
    </div>
    {filter ? <form onSubmit={find} className="panel mt-4 grid items-end gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <label>Dates<select value={period} onChange={event => { setPeriod(event.target.value); setOffset(0) }}>
        <option value="today">Today</option><option value="upcoming">Upcoming</option>
        <option value="past">Past</option><option value="all">All dates</option>
      </select></label>
      <label>Status<select value={status} onChange={event => { setStatus(event.target.value); setOffset(0) }}>
        <option value="">All statuses</option>{statuses.map(value => <option key={value} value={value}>{bookingStatusLabels[value]}</option>)}
      </select></label>
      <label>Customer, phone, service or reference<input value={search} maxLength={120} onChange={event => setSearch(event.target.value)} /></label>
      <button type="submit" className="primary">Search {words.bookings.toLowerCase()}</button>
      <label className="flex items-center gap-2"><input type="checkbox" checked={needsVerification}
        onChange={event => { setNeedsVerification(event.target.checked); setOffset(0) }}/>Needs verification</label>
      <label className="flex items-center gap-2"><input type="checkbox" checked={refundOnly}
        onChange={event => { setRefundOnly(event.target.checked); setOffset(0) }}/>Refund review due</label>
    </form> : <div className={'mt-4 grid gap-4 ' + (month ? 'lg:grid-cols-2 lg:items-start' : '')}>
      <section className="panel min-w-0" aria-label="Booking calendar">{calendarPanel}</section>
      <section className="min-w-0 space-y-3" aria-label="Selected day">
        <h2 className="font-bold">{dayFormat.format(utc(selected))}</h2>
        {daily.error && <p role="alert">{daily.error}</p>}
        {!daily.data && !daily.error && <p role="status">Loading bookings…</p>}
        {daily.data && <>
          {!daily.data.total && !daily.data.closed.length && <div className="panel">
            <p>No {words.bookings.toLowerCase()} on {dayFormat.format(utc(selected))}.</p>
            <button className="primary mt-3" onClick={() => quickAdd?.({ day: selected })}>Add a booking</button>
          </div>}
          <DayTimeline day={daily.data} reload={daily.reload}/>
          {!!daily.data.cancelled && <button className="secondary" onClick={() => {
            setStatus('CANCELLED'); setPeriod('all'); setSearchDate(selected); setSearch(''); setQuery('')
            setNeedsVerification(false); setRefundOnly(false); setFutureStaff(''); setOffset(0); setFilter(true)
          }}>{daily.data.cancelled} cancelled</button>}
          {daily.data.total > 50 && <nav className="flex justify-between gap-3" aria-label="Day bookings pages">
            <button className="secondary" disabled={!offset} onClick={() => setOffset(offset - 50)}>Previous</button>
            <button className="secondary" disabled={offset + 50 >= daily.data.total}
              onClick={() => setOffset(offset + 50)}>Next</button>
          </nav>}
        </>}
      </section>
    </div>}
    {filter && futureStaff && <p className="panel mt-4 flex flex-wrap items-center justify-between gap-3">
      <span>Future {words.bookings.toLowerCase()} of one staff member.</span>
      <button type="button" className="secondary" onClick={() => { setFutureStaff(''); setOffset(0) }}>Show all</button></p>}
    {error && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-4 text-red-700">{error}</p>}
    {filter && loading && <div role="status" aria-label="Loading bookings" className="panel mt-6 h-48 animate-pulse" />}
    {filter && !loading && !error && page?.items.length === 0 && <div className="panel mt-6">
      <p>No {words.bookings.toLowerCase()} match these filters.</p>
    </div>}
    {filter && page && page.items.length > 0 && <>
      <ol className="mt-4 space-y-4">{page.items.map(booking => <li key={booking.id}>
        <BookingCard booking={booking} actions={actions} compact/>
      </li>)}</ol>
      {page.total > 25 && <nav className="mt-6 flex items-center justify-between gap-3" aria-label="Booking pages">
        <button className="secondary" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</button>
        <p>{offset + 1}–{Math.min(offset + 25, page.total)} of {page.total}</p>
        <button className="secondary" disabled={offset + 25 >= page.total || loading} onClick={() => setOffset(offset + 25)}>Next</button>
      </nav>}
    </>}
    {/* The detail and its actions remain in the stable booking address. */}
  </div>
}
