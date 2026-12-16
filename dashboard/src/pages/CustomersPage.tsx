import { useEffect, useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import type { CustomerPage } from '../lib/types'

export function CustomersPage() {
  const [result, setResult] = useState<{ key: string; page: CustomerPage | null; error: string }>({ key: '', page: null, error: '' })
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [exporting, setExporting] = useState(false)
  const [exportError, setError] = useState('')
  const requestKey = JSON.stringify([offset, query])
  const loading = result.key !== requestKey
  const page = loading ? null : result.page
  const error = exportError || (loading ? '' : result.error)

  useEffect(() => {
    const controller = new AbortController()
    api.get<CustomerPage>('/merchants/me/customers', {
      signal: controller.signal, params: { search: query, offset, limit: 25 },
    }).then(({ data }) => { if (!controller.signal.aborted) setResult({ key: requestKey, page: data, error: '' }) })
      .catch((requestError) => { if (!controller.signal.aborted) setResult({ key: requestKey, page: null, error: errorMessage(requestError) }) })
    return () => controller.abort()
  }, [offset, query, requestKey])

  async function exportCsv() {
    setExporting(true)
    setError('')
    try {
      const { data } = await api.get<Blob>('/merchants/me/customers/export.csv', {
        responseType: 'blob', params: { search: query },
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
      <div><h1 className="text-3xl font-bold">Customers</h1><p className="mt-2 text-[#68756e]">Bookings count confirmed, attended and no-show visits. Cancelled bookings and unpaid holds are excluded.</p></div>
      <button className="secondary" disabled={exporting} onClick={() => void exportCsv()}>{exporting ? 'Preparing…' : 'Export CSV'}</button>
    </div>
    <form onSubmit={find} className="panel mt-6 flex flex-wrap items-end gap-4">
      <label className="min-w-48 flex-1">Customer name or phone<input maxLength={120} value={search} onChange={(event) => setSearch(event.target.value)} /></label>
      <button className="primary" type="submit">Search customers</button>
    </form>
    {error && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-4 text-red-700">{error}</p>}
    {loading && <p role="status" className="mt-6">Loading customers…</p>}
    {!loading && !error && page && <>
      {page.items.length === 0 ? <p className="panel mt-6">No customers match your search.</p> : <ul className="mt-6 space-y-3">
        {page.items.map((customer) => <li key={customer.id} className="panel grid gap-2 sm:grid-cols-2">
          <div><h2>{customer.full_name}</h2><a className="mt-1 inline-block underline" href={`tel:${customer.phone_number}`}>{customer.phone_number}</a></div>
          <div className="text-sm"><p>{customer.booking_count} bookings</p><p className="mt-1 text-[#68756e]">Last attended: {customer.last_visit_date ?? 'No attended visit yet'}</p></div>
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
