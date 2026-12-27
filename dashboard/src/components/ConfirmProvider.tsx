import { useCallback, useRef, useState, type ReactNode } from 'react'

import { ConfirmContext } from '../lib/confirm'
import { Sheet } from './Sheet'

type Pending = {
  title: string
  note?: string
  accept?: string
  resolve: (value: { confirmed: boolean; note?: string }) => void
}

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const pending = useRef<Pending | null>(null)
  const [question, setQuestion] = useState<Pending | null>(null)
  const confirm = useCallback((title: string, options?: { note?: string; accept?: string }) =>
    new Promise<{ confirmed: boolean; note?: string }>(resolve => {
      pending.current?.resolve({ confirmed: false })
      pending.current = { title, ...options, resolve }
      setQuestion(pending.current)
    }), [])
  const finish = (confirmed: boolean, note?: string) => {
    const active = pending.current
    pending.current = null
    setQuestion(null)
    active?.resolve({ confirmed, note })
  }

  return <ConfirmContext.Provider value={confirm}>
    {children}
    {question && <Sheet title={question.title} onClose={() => finish(false)}>
      <form className="space-y-3" onSubmit={event => {
        event.preventDefault()
        const note = new FormData(event.currentTarget).get('note')
        finish(true, typeof note === 'string' ? note.trim() || undefined : undefined)
      }}>
        {question.note && <label>{question.note}<textarea name="note" maxLength={300} rows={3}/></label>}
        <button className="primary w-full">{question.accept ?? 'Continue'}</button>
        <button type="button" className="secondary w-full" onClick={() => finish(false)}>Go back</button>
      </form>
    </Sheet>}
  </ConfirmContext.Provider>
}

