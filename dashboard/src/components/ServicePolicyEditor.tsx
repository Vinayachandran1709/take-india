import { Link } from 'react-router-dom'

import type { Service } from '../lib/types'

export function ServicePolicyEditor({ service }: {
  service: Service; onSaved: () => Promise<unknown>
}) {
  return <div className="mt-4 text-sm">
    <p>Customer changes: cancellation {service.allow_cancellations ? `${service.cancel_cutoff_hours}h` : 'disabled'}; rescheduling {service.reschedule_cutoff_hours === null ? 'disabled' : `${service.reschedule_cutoff_hours}h`}.</p>
    <Link className="mt-2 inline-block font-semibold text-[#176848] underline" to="/dashboard/settings">Manage the unified business policy</Link>
  </div>
}
