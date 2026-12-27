import { useState } from 'react'

import { api, errorMessage } from '../lib/api'
import { rupees } from '../lib/money'

type Row = {title:string; price:string; duration_minutes:number; booking_mode:'APPOINTMENT'; category:string}
export function ManyServices() {
  const [text,setText] = useState('')
  const [rows,setRows] = useState<Row[]>()
  const [id,setId] = useState(() => crypto.randomUUID())
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [message,setMessage] = useState('')

  function preview() {
    setError(''); setMessage(''); setRows(undefined)
    const lines = text.trim().split(/\r?\n/).filter(line=>line.trim())
    if (!lines.length || lines.length>50) { setError('Enter between 1 and 50 services.'); return }
    const parsed: Row[] = []
    for (const [index,line] of lines.entries()) {
      const match = line.trim().match(/^(.+?)\s+₹?(\d+)\s+(\d+)$/)
      if (index===0 && /^name\s+price\s+minutes$/i.test(line.trim())) continue
      if (!match || match[1].length<2 || match[1].length>160 || Number(match[2])>999999999 || Number(match[3])<1 || Number(match[3])>1440) {
        setError('Row ' + (index+1) + ': enter Name, Price and Minutes.'); return
      }
      parsed.push({title:match[1].trim(),price:match[2],duration_minutes:Number(match[3]),booking_mode:'APPOINTMENT',category:'Services'})
    }
    if (!parsed.length) { setError('Enter at least one service.'); return }
    setId(crypto.randomUUID());setRows(parsed)
  }
  async function save() {
    if (busy || !rows) return
    setError('');setBusy(true)
    try {
      const {data} = await api.post<{created:number}>('/merchants/me/setup/services',{request_id:id,rows})
      setMessage(data.created + ' services added.');setText('');setRows(undefined)
    } catch (failure) {setError(errorMessage(failure))}
    finally {setBusy(false)}
  }
  return <section className="panel space-y-3">
    <h2>Add several services</h2>
    <label>Paste Name, Price and Minutes<textarea value={text} rows={5} disabled={busy} placeholder="Haircut 500 45"
      maxLength={12000} onChange={event=>{setText(event.target.value);setRows(undefined)}}/></label>
    <button className="secondary" onClick={preview} disabled={busy}>Preview services</button>
    {rows && <><div className="grid grid-cols-[minmax(0,1fr)_auto_auto] gap-3 border-b pb-2" aria-hidden="true"><span>Name</span><span>Price</span><span>Minutes</span></div>
      <ul>{rows.map((row,index)=><li className="grid grid-cols-[minmax(0,1fr)_auto_auto] gap-3 py-2" key={index}>
        <span className="break-words">{row.title}</span><span>{rupees(row.price)}</span><span>{row.duration_minutes}</span></li>)}</ul>
      <button className="primary w-full" onClick={() => void save()} disabled={busy}>{busy?'Saving…':'Save all services'}</button></>}
    {error && <p role="alert">{error}</p>}{message && <p role="status" className="owner-save-status">{message}</p>}
  </section>
}
