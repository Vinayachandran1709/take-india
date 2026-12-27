import { Link } from 'react-router-dom'

import { useDashboardQuery } from '../lib/useDashboardQuery'

const path = '/merchants/me/setup'
type Summary = { completed:number; hidden:boolean }

export function SetupNotice() {
  const {data} = useDashboardQuery<Summary>(path)
  return data && !data.hidden && data.completed<8
    ? <Link className="secondary w-full" to="/dashboard/setup">Finish setting up: {data.completed} of 8</Link>
    : null
}
