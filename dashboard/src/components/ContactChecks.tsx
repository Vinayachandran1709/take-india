import { useState } from 'react'

import { api, errorMessage } from '../lib/api'
import type { Merchant } from '../lib/types'

type PhoneCheck = { code: string; whatsapp_url: string; expires_at: string; phone: string }

export function ContactChecks({ merchant, onChecked }: {
  merchant: Merchant
  onChecked: () => void
}) {
  const [pending, setPending] = useState<PhoneCheck>()
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const number = merchant.alert_phone || merchant.owner_alert_phone || merchant.phone_number

  async function requestCheck(channel: 'email' | 'phone') {
    setBusy(true)
    setStatus('')
    setError('')
    try {
      if (channel === 'email') {
        const { data } = await api.post<{ message: string }>('/merchants/me/contact-check/email')
        setStatus(data.message)
      } else {
        setPending(undefined)
        const { data } = await api.post<Omit<PhoneCheck, 'phone'>>('/merchants/me/contact-check/phone')
        setPending({ ...data, phone: number })
      }
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  return <section className="panel mt-6" id="alerts">
    <h2>Where you get booking alerts</h2>
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
      <p className="break-all">Email · {merchant.email}</p>
      {merchant.email_verified ? <span className="tag">Confirmed</span> :
        <button className="secondary min-h-11" disabled={busy} onClick={() => void requestCheck('email')}>Send confirmation link</button>}
    </div>
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
      <p>WhatsApp · {number}</p>
      {merchant.alert_phone_verified ? <span className="tag">Confirmed</span> :
        <button className="secondary min-h-11" disabled={busy} onClick={() => void requestCheck('phone')}>Confirm on WhatsApp</button>}
    </div>
    {!merchant.alert_phone_verified && pending?.phone === number && <div className="mt-4 rounded-xl bg-[#fff8e9] p-4 text-sm text-[#614819]">
      <p>Send this message from {number}. Code: {pending.code}. It works for 15 minutes.</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <a className="primary min-h-11" target="_blank" rel="noopener noreferrer" href={pending.whatsapp_url}>Open WhatsApp</a>
        <button className="secondary min-h-11" onClick={onChecked}>I sent it</button>
      </div>
    </div>}
    {!merchant.alert_phone_verified && <p className="mt-4">Until your WhatsApp number is confirmed, alerts go to your email.</p>}
    {status && <p role="status" className="mt-3">{status}</p>}
    {error && <p role="alert" className="mt-3 rounded-xl bg-red-50 p-4 text-red-700">{error}</p>}
  </section>
}
