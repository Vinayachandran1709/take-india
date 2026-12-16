import { useEffect, useState } from 'react'

import { api, errorMessage } from '../lib/api'

export function SharePage() {
  const [share, setShare] = useState<{ url: string; qr_image: string } | null>(null)
  const [message, setMessage] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    api.get('/merchants/me/share', { signal: controller.signal }).then(({ data }) => {
      if (!controller.signal.aborted) setShare(data)
    }).catch((error) => { if (!controller.signal.aborted) setMessage(errorMessage(error)) })
    return () => controller.abort()
  }, [])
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
    {message && <p role="status" className="mt-3">{message}</p>}
  </section>
}
