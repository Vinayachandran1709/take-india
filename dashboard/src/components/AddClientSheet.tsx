import { isAxiosError } from 'axios'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { api, errorMessage } from '../lib/api'
import { Sheet } from './Sheet'

export function AddClientSheet({ onClose, onSaved }: { onClose: () => void; onSaved: (id: string) => void }) {
  const [id] = useState(() => crypto.randomUUID())
  const [others, setOthers] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState<{ id: string; name: string }>()

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = new FormData(event.currentTarget)
    const name = String(form.get('name'))
    const people = [...(form.has('self') ? [name] : []), ...form.getAll('person').map(String).filter(value => value.trim())]
    setBusy(true); setError(''); setSaved(undefined)
    try {
      const { data } = await api.post<{ id: string }>('/merchants/me/clients', {
        id, name, phone: form.get('phone'), people, permission: form.has('permission'),
      })
      onSaved(data.id)
    } catch (failure) {
      setError(errorMessage(failure))
      if (isAxiosError(failure) && failure.response?.data?.error?.code === 'PHONE_EXISTS') setSaved(failure.response.data.error.details)
    } finally { setBusy(false) }
  }

  return <Sheet title="Add client" onClose={() => { if (!busy) onClose() }}>
    <form className="grid gap-3 py-3" onSubmit={event => void save(event)}>
      <label>Name<input name="name" required maxLength={160} autoComplete="off"/></label>
      <label>Phone<input name="phone" type="tel" required maxLength={40} autoComplete="off"/></label>
      <fieldset className="grid gap-2"><legend>Who comes?</legend>
        <label className="control-label items-center gap-2"><input name="self" type="checkbox" defaultChecked/> The client comes</label>
        {others.map((value, index) => <label key={index}>Another person
          <input name="person" maxLength={160} value={value} autoComplete="off"
            onChange={event => setOthers(rows => rows.map((row, at) => at === index ? event.target.value : row))}/></label>)}
        {others.length < 9 && <button type="button" className="secondary" onClick={() => setOthers(rows => [...rows, ''])}>Add another person</button>}
      </fieldset>
      <label className="control-label items-start gap-2"><input name="permission" type="checkbox"/> The client agreed to booking and fee messages on WhatsApp</label>
      {error && <p role="alert" className="text-red-700">{error} {saved && <Link className="underline" to={'/dashboard/clients/' + saved.id}>Open {saved.name}</Link>}</p>}
      <button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save client'}</button>
    </form>
  </Sheet>
}
