import { type FormEvent, useState } from 'react'
import { api, errorMessage } from '../lib/api'
import type { AppointmentChoice, AppointmentOptions, Service } from '../lib/types'
import { wholeRupeeDraft } from '../lib/money'

export function AppointmentSettings({ service, onSaved }: { service: Service; onSaved: () => void }) {
  const [options, setOptions] = useState<AppointmentOptions>(
    () => {
      const saved = service.appointment_options ?? { variants: [], add_ons: [], allow_combination: false }
      return { ...saved, variants: saved.variants.map(item => ({ ...item, price: wholeRupeeDraft(item.price) })),
        add_ons: saved.add_ons.map(item => ({ ...item, price: wholeRupeeDraft(item.price) })) }
    },
  )
  const [demoSeats, setDemoSeats] = useState(service.demo_seats_per_session?.toString() ?? '')
  const [feedback, setFeedback] = useState('')
  const [saving, setSaving] = useState(false)
  const classService = service.booking_mode === 'BATCH'
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    try {
      await api.patch(`/services/${service.id}`, classService
        ? { demo_seats_per_session: demoSeats ? Number(demoSeats) : null }
        : { appointment_options: options.allow_combination || options.variants.length || options.add_ons.length ? options : null })
      setFeedback('Options saved.')
      onSaved()
    } catch (error) {
      setFeedback(errorMessage(error))
    } finally {
      setSaving(false)
    }
  }
  if (service.is_free_demo || service.booking_mode === 'CUSTOM_ORDER') return null
  return <details className="mt-4">
    <summary className="cursor-pointer font-medium">{classService ? 'Shared trial seats' : 'Variants, add-ons and combinations'}</summary>
    <form onSubmit={save} className="mt-4 space-y-4">
      <fieldset disabled={saving} className="space-y-4">
        {classService ? <>
          <label>Maximum free trial seats per class<input type="number" min="1" max="20" value={demoSeats} onChange={event => setDemoSeats(event.target.value)} /></label>
          <p className="text-sm">Trial and paid bookings share the class capacity. Leave blank to disable trial seats.</p>
        </> : <>
          <label><input type="checkbox" checked={options.allow_combination} onChange={event => setOptions({ ...options, allow_combination: event.target.checked })} />
            Allow this service in combinations with other eligible appointments</label>
          <p className="text-sm">A combined visit uses one professional. Customers select options and answer intake questions for the first service.</p>
          <OptionRows choices={options.variants} onChange={variants => setOptions({ ...options, variants })} />
          <OptionRows addOn choices={options.add_ons} onChange={add_ons => setOptions({ ...options, add_ons })} />
        </>}
        <button className="primary">Save service options</button>
      </fieldset>
      {feedback && <p role="status">{feedback}</p>}
    </form>
  </details>
}

function OptionRows({ addOn = false, choices, onChange }: {
  addOn?: boolean
  choices: AppointmentChoice[]
  onChange: (choices: AppointmentChoice[]) => void
}) {
  const kind = addOn ? 'add-on' : 'variant'
  const update = (id: string, patch: Partial<AppointmentChoice>) =>
    onChange(choices.map(choice => choice.id === id ? { ...choice, ...patch } : choice))
  return <fieldset className="space-y-2">
    <legend className="font-semibold">{addOn ? 'Add-ons' : 'Variants'}</legend>
    {choices.map(item => <div className="grid gap-2 border-b py-2 sm:grid-cols-2" key={item.id}>
      <label>Name<input required maxLength={100} value={item.label} onChange={event => update(item.id, { label: event.target.value })} /></label>
      <label>{addOn ? 'Additional price (₹)' : 'Full price (₹)'}<input required type="text" inputMode="numeric" pattern="[0-9]+" value={item.price} onChange={event => update(item.id, { price: event.target.value })} /></label>
      <label>{addOn ? 'Extra minutes' : 'Duration override (optional)'}<input type="text" inputMode="numeric" pattern="[0-9]+" required={addOn} value={item.minutes ?? ''} onChange={event => { if (/^\d*$/.test(event.target.value)) update(item.id, { minutes: event.target.value ? Number(event.target.value) : null }) }} /></label>
      {addOn && <label>Choose-one group (optional)<input maxLength={64} value={item.exclusive_group ?? ''} onChange={event => update(item.id, { exclusive_group: event.target.value || null })} /></label>}
      <button type="button" className="secondary" onClick={() => onChange(choices.filter(choice => choice.id !== item.id))}>Remove {kind}</button>
    </div>)}
    {choices.length < 12 && <button type="button" className="secondary"
      onClick={() => onChange([...choices, { id: crypto.randomUUID(), label: '', price: '', minutes: addOn ? 0 : null }])}>Add {kind}</button>}
  </fieldset>
}
