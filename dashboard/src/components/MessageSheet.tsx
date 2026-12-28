import { useEffect, useState } from 'react'

import { api, errorMessage } from '../lib/api'
import type { MessageKind } from '../lib/types'
import { Sheet } from './Sheet'

export const PLAN_NO_MESSAGE = 'Plan is active. No permission for WhatsApp messages yet.'

type Draft = { kind: MessageKind; text: string; whatsapp_url: string; task_id: string | null }

export function MessageSheet({ id, kind, name, phone, plan = false, onClose, onTaskChanged, onAdvance }: {
  id: string
  kind: MessageKind
  name: string
  phone?: string
  plan?: boolean
  onAdvance?: () => void
  onClose: () => void
  onTaskChanged: () => void
}) {
  const [draft, setDraft] = useState<Draft>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    void api.post<Draft>('/merchants/me/' + (plan ? 'plans/' : 'bookings/') + id + '/message-preview', { kind }, {
      signal: controller.signal,
    }).then(({ data }) => setDraft(data)).catch(error => {
      if (!controller.signal.aborted) setError(errorMessage(error))
    })
    return () => controller.abort()
  }, [id, kind, plan])

  async function setTask(status: 'OPENED' | 'DISMISSED', close = true) {
    if (!draft?.task_id) {
      if (close) { if (onAdvance) onAdvance(); else onClose() }
      return
    }
    setBusy(true)
    try {
      await api.post('/merchants/me/message-tasks/' + draft.task_id + '/status', { status })
      onTaskChanged()
      if (close) { if (onAdvance) onAdvance(); else onClose() }
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  async function copy() {
    if (!draft) return
    try {
      await navigator.clipboard.writeText(draft.text)
      setCopied(true)
      await setTask('OPENED', false)
    } catch {
      setError('Could not copy the message. Select the text to copy it.')
    }
  }

  return <Sheet title={'Message ' + name} onClose={onClose}>
    {!draft && !error && <p role="status" className="mt-3">Loading message…</p>}
    {draft && <>
      <label className="mt-4 block">Message<textarea rows={6} readOnly value={draft.text} /></label>
      <p className="mt-3 text-sm">This opens your own WhatsApp. Check the message and tap send. Use the WhatsApp account of your business number.</p>
    </>}
    {copied && <p role="status" className="mt-3">Message copied.</p>}
    {error && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-4 text-red-700">{error}</p>}
    {error && phone && <div className="mt-4 flex gap-2"><a className="primary" href={'https://wa.me/' + phone.replace(/\D/g, '')} target="_blank" rel="noreferrer">Chat</a>
      <a className="secondary" href={'tel:' + phone}>Call</a></div>}
    <div className="mt-4 flex flex-wrap gap-2">
      {draft && <>
        <a className="primary min-h-11" href={draft.whatsapp_url} target="_blank" rel="noopener noreferrer"
          onClick={() => void setTask('OPENED')}>Open WhatsApp</a>
        <button className="secondary min-h-11" disabled={busy} onClick={() => void copy()}>Copy message</button>
        {draft.task_id && <button className="secondary min-h-11" disabled={busy} onClick={() => void setTask('DISMISSED')}>Not needed</button>}
      </>}
    </div>
  </Sheet>
}
