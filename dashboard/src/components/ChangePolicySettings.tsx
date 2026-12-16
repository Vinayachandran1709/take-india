import { useEffect, useState, type FormEvent } from 'react'

import { api, errorMessage } from '../lib/api'

type Policy = { change_cutoff_hours: number | null; requires_owner_choice: boolean;
  legacy_service_policies: { service_id: string; title: string; allow_cancellations: boolean;
    cancel_cutoff_hours: number; reschedule_cutoff_hours: number | null }[] }

export function ChangePolicySettings() {
  const [policy, setPolicy] = useState<Policy | null>(null)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    api.get<Policy>('/merchant/me/change-policy', { signal: controller.signal })
      .then(({ data }) => setPolicy(data))
      .catch((requestError) => { if (!controller.signal.aborted) setError(errorMessage(requestError)) })
    return () => controller.abort()
  }, [])

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const cutoff = Number(new FormData(event.currentTarget).get('cutoff'))
    setBusy(true)
    setError('')
    setSaved(false)
    try {
      await api.patch('/merchant/me', { change_cutoff_hours: cutoff })
      setPolicy((current) => current ? { ...current, change_cutoff_hours: cutoff, requires_owner_choice: false } : current)
      setSaved(true)
    } catch (requestError) { setError(errorMessage(requestError)) }
    finally { setBusy(false) }
  }

  return <section className="panel mt-7"><h2>Customer change policy</h2>
    <p className="mt-2 text-sm">One cutoff applies to cancellation and rescheduling for every service. Customers can make changes only when strictly more time remains. At the cutoff or later, they contact you.</p>
    {policy?.requires_owner_choice && <div className="mt-4 rounded-xl bg-[#fff8e9] p-4">
      <p className="font-semibold">Choose your unified policy</p><p className="mt-1 text-sm">Existing policies need an explicit choice. Current customer links keep their original change behavior until you save.</p>
      <ul className="mt-2 space-y-1 text-sm">{policy.legacy_service_policies.map((service) => <li key={service.service_id}>{service.title}: cancel {service.allow_cancellations ? `${service.cancel_cutoff_hours}h` : 'disabled'}; reschedule {service.reschedule_cutoff_hours === null ? 'disabled' : `${service.reschedule_cutoff_hours}h`}</li>)}</ul>
    </div>}
    {policy && <form onSubmit={save} className="mt-4 flex flex-wrap items-end gap-4">
      <label>Hours before booking<input name="cutoff" key={policy.change_cutoff_hours ?? 'choice'} type="number" min="0" step="1" max="2147483647" required defaultValue={policy.change_cutoff_hours ?? 24} /></label>
      <button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Apply to all services'}</button>
    </form>}
    {saved && <p role="status" className="mt-3">Unified policy saved for all services.</p>}
    {error && <p role="alert" className="mt-3 text-red-700">{error}</p>}
    {!policy && !error && <p role="status" className="mt-3">Loading policy…</p>}
  </section>
}
