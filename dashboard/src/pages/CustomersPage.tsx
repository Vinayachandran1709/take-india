import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { AddClientSheet } from '../components/AddClientSheet'
import { businessWords } from '../lib/business-types'
import { useSession } from '../lib/session'
import { api, errorMessage } from '../lib/api'
import { useDashboardQuery } from '../lib/useDashboardQuery'

type ClientList = {items:{id:string; full_name:string; phone_number:string; people?:string[]; last_visit_date?:string; next_date?:string; plan?:{name:string}}[];total:number}

export function CustomersPage() {
  const { merchant } = useSession()
  const words = businessWords(merchant?.business_vertical)
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [view,setView] = useState('all')
  const [exporting, setExporting] = useState(false)
  const [adding, setAdding] = useState(false)
  const navigate = useNavigate()
  const [exportError, setError] = useState('')
  const { data: page, loading, error: queryError } = useDashboardQuery<ClientList>('/merchants/me/clients', { search: query, offset, view })
  const error = exportError || queryError

  async function exportCsv() {
    setExporting(true)
    setError('')
    try {
      const { data } = await api.get<Blob>('/merchants/me/clients/export.csv', {
        responseType: 'blob', params: { search: query, view },
      })
      const url = URL.createObjectURL(data)
      const link = document.createElement('a')
      link.href = url
      link.download = 'customers.csv'
      link.click()
      URL.revokeObjectURL(url)
    } catch (requestError) { setError(errorMessage(requestError)) }
    finally { setExporting(false) }
  }

  function find(event: FormEvent) {
    event.preventDefault()
    setQuery(search.trim())
    setOffset(0)
  }

  return <div className="mx-auto max-w-5xl">
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div><h1 className="text-3xl font-bold">{words.clients}</h1><p className="mt-2 text-[#68756e]">Find people, visits and plans.</p></div>
      <div className="flex flex-wrap gap-2"><button className="primary" onClick={() => setAdding(true)}>Add client</button><Link className="secondary" to="/dashboard/clients/import">Import from Excel</Link><button className="secondary" disabled={exporting} onClick={() => void exportCsv()}>{exporting ? 'Preparing…' : 'Export CSV'}</button></div>
    </div>
    {adding && <AddClientSheet onClose={() => setAdding(false)} onSaved={id => navigate('/dashboard/clients/' + id)}/>}
    <form onSubmit={find} className="panel mt-6 flex flex-wrap items-end gap-4">
      <label className="min-w-48 flex-1">Customer name or phone<input maxLength={120} value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      <label>Show<select value={view} onChange={event => {setView(event.target.value);setOffset(0)}}>
        <option value="all">All</option><option value="with-plan">With a plan</option>
        <option value="fees">Fees due</option><option value="not-seen">Not seen for 7 days</option>
      </select></label>
      <button className="primary" type="submit">Search {words.clients.toLowerCase()}</button>
    </form>
    {error && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-4 text-red-700">{error}</p>}
    {loading && <div role="status" aria-label="Loading customers" className="panel mt-6 h-48 animate-pulse" />}
    {page && <>
      {page.items.length === 0 ? <p className="panel mt-6">No {words.clients.toLowerCase()} match your search.</p> : <ul className="mt-6 space-y-3">
        {page.items.map((customer) => <li key={customer.id} className="panel grid gap-2 sm:grid-cols-2">
          <div><h2><Link className="break-words underline" to={'/dashboard/clients/' + customer.id}>{customer.full_name}</Link></h2><a className="mt-1 inline-block underline" href={`tel:${customer.phone_number}`}>{customer.phone_number}</a></div>
          <div className="text-sm">{customer.people?.length ? <p>{customer.people.join(', ')}</p> : null}
            <p>Last visit: {customer.last_visit_date ?? 'None'}</p>
            <p>Next booking: {customer.next_date ?? 'None'}</p>{customer.plan && <p>{customer.plan.name}</p>}</div>
        </li>)}
      </ul>}
      <nav className="mt-6 flex items-center justify-between gap-3" aria-label="Customer pages">
        <button className="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 25))}>Previous</button>
        <p>{page.total === 0 ? '0' : `${offset + 1}–${Math.min(offset + 25, page.total)}`} of {page.total}</p>
        <button className="secondary" disabled={offset + 25 >= page.total} onClick={() => setOffset(offset + 25)}>Next</button>
      </nav>
    </>}
  </div>
}
