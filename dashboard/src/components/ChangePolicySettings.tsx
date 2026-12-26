import { useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'
import { useDashboardQuery } from '../lib/useDashboardQuery'

type Policy = { customer_cancellations_allowed?: boolean; show_staff_to_customers?: boolean; change_cutoff_hours: number | null; requires_owner_choice: boolean;
  legacy_service_policies: { service_id: string; title: string; allow_cancellations: boolean;
    cancel_cutoff_hours: number; reschedule_cutoff_hours: number | null }[] }

export function ChangePolicySettings() {
  const query = useDashboardQuery<Policy>('/merchant/me/change-policy')
  const [savedPolicy, setPolicy] = useState<Policy | null>(null)
  const policy = savedPolicy ?? query.data
  const [actionError, setError] = useState('')
  const error = actionError || query.error
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const values = new FormData(event.currentTarget)
    const cutoff = Number(values.get('cutoff'))
    const preferences = { customer_cancellations_allowed: values.has('cancel'), show_staff_to_customers: values.has('staff') }
    setBusy(true)
    setError('')
    setSaved(false)
    try {
      await api.patch('/merchant/me', { change_cutoff_hours: cutoff, ...preferences })
      if (policy) setPolicy({ ...policy, ...preferences, change_cutoff_hours: cutoff, requires_owner_choice: false })
      setSaved(true)
    } catch (requestError) { setError(errorMessage(requestError)) }
    finally { setBusy(false) }
  }

  return <section className="panel mt-7"><h2>When customers can change a booking</h2>
    <p className="mt-2 text-sm">One cutoff applies to cancellation and rescheduling for every service. Customers can make changes only when strictly more time remains. At the cutoff or later, they contact you.</p>
    {policy?.requires_owner_choice && <div className="mt-4 rounded-xl bg-[#fff8e9] p-4">
      <p className="font-semibold">Choose your unified policy</p><p className="mt-1 text-sm">Existing policies need an explicit choice. Current customer links keep their original change behavior until you save.</p>
      <ul className="mt-2 space-y-1 text-sm">{policy.legacy_service_policies.map((service) => <li key={service.service_id}>{service.title}: cancel {service.allow_cancellations ? `${service.cancel_cutoff_hours}h` : 'disabled'}; reschedule {service.reschedule_cutoff_hours === null ? 'disabled' : `${service.reschedule_cutoff_hours}h`}</li>)}</ul>
    </div>}
    {policy && <form onSubmit={save} className="mt-4 flex flex-wrap items-end gap-4">
      <label>Hours before booking<input name="cutoff" key={policy.change_cutoff_hours ?? 'choice'} type="number" min="0" step="1" max="2147483647" required defaultValue={policy.change_cutoff_hours ?? 24} /></label>
      <label><input type="checkbox" name="cancel" defaultChecked={policy.customer_cancellations_allowed !== false} /> Allow customer cancellations before the cutoff</label>
      <label><input type="checkbox" name="staff" defaultChecked={policy.show_staff_to_customers !== false} /> Let customers see and choose staff</label>
      <p>When staff are hidden, an available professional is assigned internally. Rescheduling remains available before the cutoff even if customer cancellations are disabled.</p>
      <button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Apply to all services'}</button>
    </form>}
    {saved && <p role="status" className="mt-3">Unified policy saved for all services.</p>}
    {error && <p role="alert" className="mt-3 text-red-700">{error}</p>}
    {!policy && !error && <div role="status" aria-label="Loading policy" className="mt-3 h-16 animate-pulse rounded-xl bg-[#eaf0ec]" />}
  </section>
}
