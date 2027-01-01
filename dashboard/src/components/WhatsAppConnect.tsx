import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { api, errorMessage } from '../lib/api'
import { useConfirm } from '../lib/confirm'
import { useOnline } from '../lib/connection'
import { useSession } from '../lib/session'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import { loadFacebook, signUp, type Refusal, type Signup } from '../lib/whatsapp-signup'
import { HelpButton } from './HelpButton'

type Connection = {
  status: 'NOT_CONNECTED' | 'CONNECTING' | 'ALMOST_READY' | 'READY' | 'RECONNECT'
  phone: string | null; needs_payment: boolean; payment_url: string; problem: boolean; signup: Signup
}
const PATH = '/merchants/me/whatsapp'
const DISMISSED = 'typein.whatsapp-card-dismissed'
const FAILED = 'Facebook did not finish the connection. Please try again.'
const LATER = 'Use it in the WhatsApp Business app for some days, then try again.'
const REFUSED: Record<Refusal, string> = {
  TOO_NEW: 'WhatsApp says this number is too new. ' + LATER,
  AT_NUMBER: 'WhatsApp was not connected. If Facebook said that your number is not eligible, it may be too new. ' + LATER,
  CLOSED: 'WhatsApp was not connected. You can try again.',
}
const STEPS = [['CONNECTING', 'Connecting'], ['ALMOST_READY', 'Almost ready'], ['READY', 'Ready']] as const

export function WhatsAppConnect() {
  const { merchant } = useSession()
  return merchant?.customer_messages_allowed ? <Section/> : null
}

function Section() {
  const query = useDashboardQuery<Connection>(PATH)
  const confirm = useConfirm()
  const online = useOnline()
  const [busy, setBusy] = useState(false)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')
  const page = query.data
  const reload = query.reload
  const connects = page?.status === 'NOT_CONNECTED' || page?.status === 'RECONNECT'
  const waits = page?.status === 'CONNECTING' || page?.status === 'ALMOST_READY'
  const appId = page?.signup.app_id, configId = page?.signup.config_id, version = page?.signup.version

  useEffect(() => {
    if (!connects || !online || !appId || !configId || !version) return
    let shown = true
    loadFacebook({ app_id: appId, config_id: configId, version })
      .then(() => { if (shown) setReady(true) })
      .catch(() => { if (shown) setError('Facebook did not open. Check your internet and open this page again.') })
    return () => { shown = false }
  }, [connects, online, appId, configId, version])
  useEffect(() => {
    if (!waits) return
    const id = window.setInterval(() => {
      if (document.visibilityState === 'visible' && navigator.onLine) reload()
    }, 10_000)
    return () => window.clearInterval(id)
  }, [waits, reload])

  const shown = Boolean(page)
  useEffect(() => {
    if (shown && window.location.hash === '#whatsapp') document.getElementById('whatsapp')?.scrollIntoView()
  }, [shown])

  async function connect() {
    if (busy || !online || !page) return
    setBusy(true); setError('')
    let result
    try { result = await signUp(page.signup) }
    catch { setError(FAILED); setBusy(false); return }
    if (typeof result === 'string') { setError(REFUSED[result]); setBusy(false); return }
    try { await api.post(PATH + '/connect', result) }
    catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  async function disconnect() {
    if (busy || !online || !(await confirm(
      'Disconnect your WhatsApp? Your app and chats stay. You send customer messages yourself again.',
      { accept: 'Disconnect' })).confirmed) return
    setBusy(true); setError('')
    try { await api.delete(PATH) }
    catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }

  const position = STEPS.findIndex(([status]) => status === page?.status)
  const problem = error || query.error || (page?.problem && page.status !== 'READY'
    ? 'WhatsApp has not accepted everything yet. You send customer messages yourself until then.' : '')
  return <section id="whatsapp" className="panel mt-6">
    <h2>{page && !connects ? 'Your WhatsApp' : 'Connect your WhatsApp'}</h2>
    {!page && !query.error && <p role="status" className="mt-3">Loading…</p>}
    {page && connects && <>
      {page.status === 'RECONNECT' && <p className="mt-3">Your WhatsApp is not connected any more. You send customer messages yourself until you connect it again.</p>}
      <p className="mt-3">Customers get booking messages automatically from your own number.</p>
      <ol className="mt-3 list-decimal space-y-1 pl-5">
        <li>Use WhatsApp Business app on your phone</li>
        <li>Log in with Facebook</li>
        <li>Scan the code</li>
      </ol>
      <p className="mt-3">WhatsApp also sends us your recent chats and contacts. We throw them away at once and never save them.</p>
      <button className="primary mt-4 w-full sm:w-auto" disabled={busy || !online || !ready} onClick={() => void connect()}>
        {busy ? 'Connecting…' : 'Connect my WhatsApp'}
      </button>
    </>}
    {page && !connects && <>
      {page.phone && <p className="mt-3 break-words">{page.phone}</p>}
      <ol aria-label="Connection" className="mt-3 grid grid-cols-3 gap-2 text-center text-sm">
        {STEPS.map(([status, label], index) => <li key={status} aria-current={index === position ? 'step' : undefined}
          className={'rounded-xl p-2 ' + (index <= position ? 'bg-[#dff2e8] font-bold text-[#123c2d]' : 'bg-[#f1f4f2]')}>{label}</li>)}
      </ol>
      {page.status === 'READY'
        ? <p className="mt-3">Customers get booking messages from your number.</p>
        : page.needs_payment ? <div className="mt-3">
          <p>Add a payment method at Meta. Meta charges you for these messages.</p>
          <a className="primary mt-3" href={page.payment_url} target="_blank" rel="noreferrer">Add payment method</a>
        </div> : <p className="mt-3">WhatsApp checks your messages. This can take some hours. You can close this page.</p>}
      <button className="secondary mt-4 min-h-11" disabled={busy || !online} onClick={() => void disconnect()}>Disconnect</button>
    </>}
    {problem && <div className="mt-4 space-y-2"><p role="alert" className="text-red-700">{problem}</p><HelpButton/></div>}
  </section>
}

/** One card on Today until the owner connected or closed it. */
export function WhatsAppCard() {
  const { merchant } = useSession()
  const key = `${DISMISSED}.${merchant?.id}`
  const [closed, setClosed] = useState(() => localStorage.getItem(key) === 'yes')
  const allowed = Boolean(merchant?.customer_messages_allowed)
  const { data } = useDashboardQuery<Connection>(PATH, undefined, allowed)
  if (!allowed || !data || (data.status !== 'RECONNECT' && (closed || data.status !== 'NOT_CONNECTED'))) return null
  const lost = data.status === 'RECONNECT'
  return <section className="panel" aria-labelledby="whatsapp-card">
    <h2 id="whatsapp-card">{lost ? 'Connect your WhatsApp again' : 'Connect your WhatsApp'}</h2>
    <p className="mt-2">{lost ? 'Customers do not get automatic messages now.'
      : 'Customers get booking messages automatically from your own number.'}</p>
    <div className="mt-3 flex flex-wrap gap-2">
      <Link className="primary" to="/dashboard/settings#whatsapp">Connect</Link>
      {!lost && <button className="secondary" onClick={() => { localStorage.setItem(key, 'yes'); setClosed(true) }}>Close</button>}
    </div>
  </section>
}
