import { useState } from 'react'
import { api, errorMessage } from '../lib/api'
import { useConfirm } from '../lib/confirm'

export function PrivateLink({ id }: { id: string }) {
  const confirm = useConfirm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [url, setUrl] = useState('')
  async function share(reset = false) {
    if (reset && !(await confirm('All old links for this booking will stop working. Continue?')).confirmed) return
    setUrl('')
    setError(''); setBusy(true)
    try {
      const {data} = await api.post<{url:string}>(`/merchants/me/bookings/${id}/manage-link${reset ? '/reset' : ''}`)
      try { await navigator.clipboard.writeText(data.url); setError(reset ? 'New link copied. Old links no longer work.' : 'Copied. Share only with the customer.') }
      catch { setUrl(data.url); if (reset) setError('Old links no longer work.') }
    } catch (err) { setError(errorMessage(err)) }
    finally { setBusy(false) }
  }
  return <div className="mt-3 flex flex-wrap gap-2">
    <button className="secondary" disabled={busy} onClick={() => void share()}>Copy private link</button>
    <button className="secondary min-h-11" disabled={busy} onClick={() => void share(true)}>Make a new link</button>
    {url && <label>Copy privately<input readOnly value={url} onFocus={e => e.target.select()} onBlur={() => setUrl('')} /></label>}
    {error && <span role="status">{error}</span>}
  </div>
}
