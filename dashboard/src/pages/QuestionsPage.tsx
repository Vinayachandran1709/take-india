import { useCallback, useState, type FormEvent } from 'react'
import { useBeforeUnload, useBlocker } from 'react-router-dom'
import { api, errorMessage } from '../lib/api'
import { Sheet } from '../components/Sheet'
import { useSession } from '../lib/session'
import { useDashboardQuery } from '../lib/useDashboardQuery'

type Faq = { question: string; answer: string; is_active: boolean }

const everyone = ['Where are you, and is there parking?', 'How early should I come?',
  'How do I pay?', 'Can I change or cancel my booking?']
const suggestions: Record<string, string[]> = {
  SALON: ['Do you serve women, men and children?', 'Is the price different for long hair?', 'Which products do you use?'],
  NAIL_STUDIO: ['Do you remove old gel or extensions?', 'Can I bring a design photo?', 'Is nail art extra?'],
  BRIDAL_STUDIO: ['Do you offer a trial?', 'Do you come to the venue?', 'Are hairstyling and draping included?', 'How early should I book for a wedding?'],
  YOGA_DANCE: ['Can beginners join?', 'Can I try one class first?', 'What should I wear or bring?', 'Which age groups can join?'],
  BEAUTY_CLINIC: ['Do I need a consultation first?', 'Who will I see at my visit?', 'How should I prepare for my visit?'],
  HEALTH_WELLNESS: ['Do I need to bring reports?', 'Who will I see at my visit?', 'How long is a visit?'],
  EDUCATION: ['Which age groups can join?', 'Can I try one class first?', 'What happens if a class is missed?', 'Do I need my own instrument or books?'],
  GYM_FITNESS: ['Can I try one session first?', 'Is there a joining fee?', 'Do you offer personal training?', 'What are your timings?'],
  PET_GROOMING: ['Which pets do you groom?', 'Is the price different by size?', 'What if my pet is nervous?', 'Do you need vaccination details?'],
  REPAIRS: ['How long does a repair take?', 'Do you give a warranty?', 'Is there a checking fee?', 'Do you come home?'],
  PROFESSIONAL: ['Is the meeting online or in person?', 'What should I prepare?', 'Is the first call free?'],
}
const max = 12

export function QuestionsPage() {
  const { merchant } = useSession()
  const query = useDashboardQuery<Faq[]>('/merchants/me/faqs')
  const share = useDashboardQuery<{url: string}>('/merchants/me/share')
  const [draft, setDraft] = useState<Faq[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const rows = draft ?? query.data ?? []
  const dirty = draft !== null && JSON.stringify(draft) !== JSON.stringify(query.data ?? [])
  const blocker = useBlocker(dirty)

  useBeforeUnload(useCallback(event => {
    if (dirty) {
      event.preventDefault()
      event.returnValue = ''
    }
  }, [dirty]))

  function add(question = '') {
    if (!busy && rows.length < max) setDraft([...rows, { question, answer: '', is_active: true }])
  }
  function edit(index: number, update: Partial<Faq>) {
    setDraft(rows.map((item, position) => position === index ? { ...item, ...update } : item))
  }
  function move(index: number, delta: number) {
    const next = [...rows]
    const other = index + delta
    if (other < 0 || other >= next.length) return
    const entry = next[index]
    next[index] = next[other]
    next[other] = entry
    setDraft(next)
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true); setMessage('')
    try {
      await api.put('/merchants/me/faqs', rows)
      setDraft(null); query.reload(); setMessage('Questions saved.')
    } catch (failure) { setMessage(errorMessage(failure)) }
    finally { setBusy(false) }
  }
  async function copy(answer: string) {
    if (!share.data?.url) return
    try {
      await navigator.clipboard.writeText(answer + '\n\nBook here: ' + share.data.url)
      setMessage('Reply copied.')
    } catch { setMessage('Could not copy the reply.') }
  }

  const questions = [...everyone, ...(suggestions[merchant?.business_vertical ?? ''] ?? [])]
    .filter(question => !rows.some(item => item.question.trim().toLowerCase() === question.toLowerCase()))

  return <div className="mx-auto max-w-4xl">
    {blocker.state === 'blocked' && <Sheet title="Leave with unsaved changes?" onClose={blocker.reset}>
      <button className="primary w-full" onClick={blocker.proceed}>Leave without saving</button>
      <button className="secondary mt-2 w-full" onClick={blocker.reset}>Keep editing</button>
    </Sheet>}
    <h1 className="text-3xl font-bold">Common questions</h1>
    <p className="mt-2 text-sm">Answers show on your store. You can also copy one to reply in WhatsApp or Instagram.</p>
    {query.error && <p role="alert" className="mt-4 text-red-700">{query.error}</p>}
    {!query.data && !query.error && <div role="status" aria-label="Loading questions" className="panel mt-5 h-16 animate-pulse" />}
    {query.data && <form onSubmit={save} className="panel mt-5 space-y-4">
      <fieldset disabled={busy} className="space-y-4">
        {rows.map((row, index) => <div key={index} className="grid gap-3 border-b pb-4">
          <label>Question<input required minLength={3} maxLength={120} value={row.question}
            onChange={event => edit(index, { question: event.target.value })} /></label>
          <label>Answer<textarea aria-label="Answer" required minLength={2} maxLength={500} value={row.answer} rows={3}
            onChange={event => edit(index, { answer: event.target.value })} /></label>
          <label className="flex min-h-11 items-center gap-2"><input type="checkbox" checked={row.is_active}
            onChange={event => edit(index, { is_active: event.target.checked })} />Show on store</label>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="secondary min-h-11" onClick={() => move(index, -1)} disabled={index === 0}>Move up</button>
            <button type="button" className="secondary min-h-11" onClick={() => move(index, 1)} disabled={index === rows.length - 1}>Move down</button>
            <button type="button" className="secondary min-h-11"
              onClick={() => setDraft(rows.filter((_, position) => position !== index))}>Remove</button>
            <button type="button" className="secondary min-h-11" onClick={() => void copy(row.answer)}
              disabled={!share.data?.url || !row.answer.trim()}>Copy reply</button>
          </div>
        </div>)}
        <div className="flex flex-wrap gap-2">
          <button type="button" className="secondary min-h-11" onClick={() => add()} disabled={rows.length >= max}>Add question</button>
          <button className="primary min-h-11" disabled={!dirty}>{busy ? 'Saving…' : 'Save'}</button>
        </div>
        {questions.length > 0 && rows.length < max && <div className="space-y-2">
          <h2 className="font-semibold">Suggested questions</h2>
          <div className="flex flex-wrap gap-2">{questions.map(question => <button key={question} type="button"
            className="secondary min-h-11" onClick={() => add(question)}>{question}</button>)}</div>
        </div>}
      </fieldset>
      {message && <p role="status">{message}</p>}
    </form>}
  </div>
}
