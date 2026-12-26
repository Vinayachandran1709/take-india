import { Link } from 'react-router-dom'

import type { Service } from '../lib/types'
import { useSession } from '../lib/session'

export function ServicePolicyEditor({ service }: {
  service: Service; onSaved: () => Promise<unknown>
}) {
  const { merchant } = useSession()
  const cutoff = merchant?.change_cutoff_hours
  return <div className="mt-4 text-sm">
    {cutoff != null ? <p>{merchant?.customer_cancellations_allowed === false
      ? 'Customers can move but not cancel online until ' + cutoff + ' hours before.'
      : 'Customers can change bookings until ' + cutoff + ' hours before.'}</p> : <p>Customer changes: cancellation {service.allow_cancellations ? `${service.cancel_cutoff_hours}h` : 'disabled'}; rescheduling {service.reschedule_cutoff_hours === null ? 'disabled' : `${service.reschedule_cutoff_hours}h`}.</p>}
    <Link className="mt-2 inline-block font-semibold text-[#176848] underline" to="/dashboard/settings">Manage the unified business policy</Link>
  </div>
}
