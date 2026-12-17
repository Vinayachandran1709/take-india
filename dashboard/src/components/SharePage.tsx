import { useState } from 'react'

import { useDashboardQuery } from '../lib/useDashboardQuery'

export function SharePage() {
  const { data: share, error } = useDashboardQuery<{ url: string; qr_image: string }>('/merchants/me/share')
  const [message, setMessage] = useState('')
  async function copy() {
    if (!share) return
    try { await navigator.clipboard.writeText(share.url); setMessage('Booking link copied.') }
    catch { setMessage('Select the link below to copy it manually.') }
  }
  return <section className="panel mt-7"><h2>Share your booking page</h2>
    {share && <><label className="mt-4 block">Public booking link<input readOnly value={share.url} onFocus={(event) => event.target.select()} /></label>
      <div className="mt-4 flex flex-wrap gap-3"><button className="secondary" onClick={() => void copy()}>Copy link</button>
        <a className="secondary" href={`https://wa.me/?text=${encodeURIComponent(`Book with us: ${share.url}`)}`} target="_blank" rel="noopener noreferrer">Share on WhatsApp</a>
        <a className="secondary" download="booking-page-qr.png" href={share.qr_image}>Download QR PNG</a></div>
      <img className="mt-4 h-48 w-48" src={share.qr_image} width={192} height={192} alt="QR code for your public booking page" /></>}
    {error && <p role="alert" className="mt-3">{error}</p>}
    {message && <p role="status" className="mt-3">{message}</p>}
  </section>
}
