import { TimeInput } from './TimeInput'
import { useState, type FormEvent } from 'react'
import { api, errorMessage } from '../lib/api'
import type { Staff, TimeWindow } from '../lib/types'

const weekdays = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']

export function WorkingWindows({ label, windows, onChange, max = 4 }: {
  label: string
  windows: TimeWindow[]
  onChange: (windows: TimeWindow[]) => void
  max?: number
}) {
  return <div className="space-y-2">
    {windows.map(({ start, end }, index) => <div key={index} className="grid min-w-0 gap-2 sm:grid-cols-2">
      <TimeInput required value={start.slice(0, 5)} aria-label={`${label} window ${index + 1} starts`} onChange={event => onChange(windows.map((window, i) => i === index ? { ...window, start: event.target.value } : window))} />
      <TimeInput required value={end.slice(0, 5)} aria-label={`${label} window ${index + 1} ends`} onChange={event => onChange(windows.map((window, i) => i === index ? { ...window, end: event.target.value } : window))} />
      <button type="button" className="secondary text-xs" onClick={() => onChange(windows.filter((_, i) => i !== index))}>Remove window {index + 1}</button>
    </div>)}
    {windows.length < max && <button type="button" className="secondary" onClick={() => onChange([...windows, { start: '', end: '' }])}>Add time window</button>}
  </div>
}

export function StaffHours({ member, onSaved }: { member: Staff; onSaved: () => void }) {
  const [hours, setHours] = useState<Record<string, TimeWindow[]>>(member.weekly_hours ?? {})
  const [feedback, setFeedback] = useState('')
  const [saving, setSaving] = useState(false)
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setFeedback('')
    try {
      await api.patch(`/staff/${member.id}`, { weekly_hours: hours })
      setFeedback('Weekly availability saved.')
      onSaved()
    } catch (error) {
      setFeedback(errorMessage(error))
    } finally {
      setSaving(false)
    }
  }
  return <details className="mt-4">
    <summary className="cursor-pointer font-medium">{member.name} · weekly availability</summary>
    <form onSubmit={save} className="mt-4 space-y-3">
      <fieldset disabled={saving} className="space-y-3">
        <p className="text-sm">Add separate windows around breaks. Existing bookings keep their times.</p>
        {weekdays.map((day, index) => {
          const windows = hours[index]
          const mode = windows === undefined ? 'inherit' : windows.length ? 'custom' : 'off'
          return <div key={day} className="border-b pb-2">
            <label>{day}<select value={mode} onChange={event => {
              const next = { ...hours }
              if (event.target.value === 'inherit') delete next[index]
              else if (event.target.value === 'off') next[index] = []
              else next[index] = [{ start: '10:00', end: '20:00' }]
              setHours(next)
            }}><option value="inherit">Follow business schedule</option><option value="off">Day off</option><option value="custom">Custom hours</option></select></label>
            {mode === 'custom' && <WorkingWindows label={`${member.name} ${day}`} windows={windows} onChange={value => setHours({ ...hours, [index]: value })} />}
          </div>
        })}
        <button className="primary">Save availability</button>
      </fieldset>
      {feedback && <p role="status">{feedback}</p>}
    </form>
  </details>
}
