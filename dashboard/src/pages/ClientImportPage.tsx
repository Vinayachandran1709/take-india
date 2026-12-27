import { useState } from 'react'
import { Link } from 'react-router-dom'

import { api, errorMessage } from '../lib/api'
import { businessWords } from '../lib/business-types'
import { useSession } from '../lib/session'

type Mapping = Record<string, number | null>
type Preview = { headers:string[]; columns:string[]; mapping:Mapping; note_ignored:boolean; ready_count:number;
  errors:{row:number; message:string}[]; ready:{row:number; name:string; person:string; plan_name:string; paid_till:string | null; last_visit:string | null}[] }
const label: Record<string,string> = {name:'Name', phone:'Phone', person:'Person', plan:'Plan', batch:'Batch', fee:'Fee',
  paid_till:'Paid till', sessions_left:'Sessions left', last_visit:'Last visit', note:'Note'}
function words(day: string | null) {
  return day ? new Date(day + 'T12:00:00Z').toLocaleDateString('en-IN',{day:'numeric',month:'long',year:'numeric',timeZone:'UTC'}) : '—'
}

export function ClientImportPage() {
  const { merchant } = useSession()
  const [file,setFile] = useState<File>()
  const [preview,setPreview] = useState<Preview>()
  const [mapping,setMapping] = useState<Mapping>()
  const [permission,setPermission] = useState(false)
  const [receipt,setReceipt] = useState<{created:number; updated:number}>()
  const [requestId,setId] = useState(() => crypto.randomUUID())
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [offset,setOffset] = useState(0)
  const root = '/merchants/me/clients'
  const selected = mapping ?? preview?.mapping
  const noun = businessWords(merchant?.business_vertical).clients.toLowerCase()

  async function submit(save: boolean) {
    if (!file || busy) return
    setError(''); setBusy(true)
    try {
      const format = file.name.split('.').pop()?.toLowerCase()
      if (!['csv','xlsx'].includes(format ?? '') || file.size > 2*1024*1024) throw new Error('Choose a CSV or Excel file no bigger than 2 MB.')
      const params = {format, mapping: selected ? JSON.stringify(selected) : undefined,
        ...(save ? {permission, request_id:requestId} : {})}
      const request = {params, headers:{'Content-Type':'application/octet-stream'}}
      if (save) setReceipt((await api.post<{created:number;updated:number}>(root+'/import',file,request)).data)
      else {
        const {data} = await api.post<Preview>(root+'/import/preview',file,request)
        setPreview(data); setMapping(undefined); setOffset(0)
      }
    } catch (failure) { setError(file.size>2*1024*1024 ? 'Choose a file no bigger than 2 MB.' : errorMessage(failure)) }
    finally { setBusy(false) }
  }
  async function example() {
    try {
      const { data } = await api.get<Blob>(root+'/example.csv',{responseType:'blob'})
      const url = URL.createObjectURL(data)
      const link = document.createElement('a'); link.href = url; link.download = 'clients-example.csv'; link.click()
      window.setTimeout(() => URL.revokeObjectURL(url),1000)
    } catch (failure) { setError(errorMessage(failure)) }
  }

  return <div className="mx-auto max-w-4xl space-y-4"><h1 className="text-2xl font-bold">Import from Excel</h1>
    <section className="panel grid gap-3"><p>This is easier on a laptop. Choose a .xlsx or .csv file, up to 2 MB and 2,000 rows. We read the first sheet.</p>
      <button className="secondary" onClick={() => void example()}>Download example file</button>
      <label>File<input type="file" accept=".xlsx,.csv" disabled={busy} onChange={event => {
        setFile(event.target.files?.[0]);setPreview(undefined);setMapping(undefined);setReceipt(undefined);setPermission(false);setId(crypto.randomUUID());setError('')
      }}/></label>
      <button className="primary" disabled={!file || busy} onClick={() => void submit(false)}>{busy?'Checking…':'Preview'}</button>
    </section>
    {error && <p role="alert" className="text-red-700">{error}</p>}
    {receipt ? <section className="panel"><p role="status">{receipt.created} added · {receipt.updated} updated.</p><Link className="underline" to="/dashboard/clients">Open {noun}</Link></section>
      : preview && <section className="panel space-y-3"><h2>Preview</h2>
        {preview.note_ignored && <p>The clinic’s Note column is ignored.</p>}
        <div className="grid gap-2 sm:grid-cols-2">{preview.columns.filter(item => item !== 'note' || !preview.note_ignored).map(item => <label key={item}>{label[item]}<select value={selected?.[item] ?? ''} onChange={event=>{
          setMapping({...selected, [item]:event.target.value ? Number(event.target.value) : null}); setId(crypto.randomUUID())
        }}><option value="">Skip</option>{preview.headers.map((header,index)=><option key={index} value={index}>{header || 'Column ' + (index+1)}</option>)}</select></label>)}</div>
        {mapping ? <p>Preview your new column choices before importing.</p> : <>
          <h3 className="font-bold">{preview.ready_count} ready · {preview.errors.length} with a problem</h3>
          {preview.errors.length>0 && <ul className="max-h-64 overflow-y-auto">{preview.errors.map(item => <li key={item.row}>Row {item.row}: {item.message}</li>)}</ul>}
          <ul>{preview.ready.slice(offset,offset+20).map(row=><li className="border-b py-2" key={row.row}><strong className="break-words">{row.person}</strong>
            {row.plan_name && <span> · {row.plan_name}</span>}{row.paid_till && <p>Paid till {words(row.paid_till)}</p>}
            {row.last_visit && <p>Last visit {words(row.last_visit)}</p>}</li>)}</ul>
          {preview.ready_count>20 && <nav className="flex gap-2" aria-label="Import preview pages">
            <button className="secondary" disabled={!offset} onClick={() => setOffset(offset-20)}>Previous</button>
            <button className="secondary" disabled={offset+20>=preview.ready_count} onClick={() => setOffset(offset+20)}>Next</button>
          </nav>}
          <label className="control-label"><input type="checkbox" checked={permission} onChange={event=>setPermission(event.target.checked)}/> These people agreed to WhatsApp messages from my business about their bookings and fees.</label>
          <button className="primary" disabled={!preview.ready_count || busy} onClick={() => void submit(true)}>{busy?'Saving…':`Import ${preview.ready_count} ${noun}`}</button>
        </>}
        <Link className="underline" to="/dashboard/plans">Open plan offers</Link>
      </section>}
  </div>
}
