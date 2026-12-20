import { useState } from 'react'
import { api, errorMessage } from '../lib/api'

export function PrivateLink({ id, phone, consent, pending }: { id: string; phone: string; consent?: boolean; pending: boolean }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [url, setUrl] = useState('')
  async function share(whatsapp: boolean) {
    setError(''); setBusy(true)
    try {
      const {data} = await api.post<{url:string}>(`/merchants/me/bookings/${id}/manage-link`)
      if (whatsapp) {
        const digits = phone.replace(/\D/g, '')
        window.location.assign(`https://wa.me/${digits.length === 10 ? '91' : ''}${digits}?text=${encodeURIComponent(data.url)}`)
      } else {
        try { await navigator.clipboard.writeText(data.url); setError('Copied. Share only with the customer.') }
        catch { setUrl(data.url) }
      }
    } catch (err) { setError(errorMessage(err)) }
    finally { setBusy(false) }
  }
  return <div className="mt-3 flex flex-wrap gap-2">
    <button className="secondary" disabled={busy} onClick={() => void share(false)}>Copy private {pending ? 'payment' : 'booking'} link</button>
    {consent && <button className="secondary" disabled={busy} onClick={() => void share(true)}>Share on WhatsApp</button>}
    {url && <label>Copy privately<input readOnly value={url} onFocus={e => e.target.select()} onBlur={() => setUrl('')} /></label>}
    {error && <span role="status">{error}</span>}
  </div>
}
