import { Link } from 'react-router-dom'

import { StaffHours } from '../components/WorkingWindows'
import type { Staff } from '../lib/types'
import { useDashboardQuery } from '../lib/useDashboardQuery'

export function StaffHoursPage() {
  const { data, error, reload } = useDashboardQuery<Staff[]>('/staff')
  const staff = data?.filter(member => member.is_active)
  return <div className="mx-auto max-w-3xl"><h1 className="text-3xl font-bold">Staff hours</h1>
    <p className="mt-2 text-[#68756e]">Set working days and breaks for each person.</p>
    {error && <p role="alert" className="mt-4 text-red-700">{error}</p>}
    {!data && !error && <div role="status" aria-label="Loading staff" className="panel mt-6 h-48 animate-pulse"/>}
    {staff && <section className="panel mt-6">
      {staff.map(member => <StaffHours key={member.id} member={member} onSaved={reload}/>)}
      {!staff.length && <p>No staff yet. <Link className="underline" to="/dashboard/services">Add staff</Link></p>}
    </section>}
  </div>
}
