import { useState } from 'react'
import { Link } from 'react-router-dom'

export function ClassRoster({ scheduleId, initialDate, dated }: {
  scheduleId: string; initialDate: string; dated: boolean
}) {
  const [day, setDay] = useState(initialDate)
  return <div className="my-2 flex flex-wrap items-end gap-2">
    {!dated && <label>Class date<input type="date" value={day} onChange={event => setDay(event.target.value)}/></label>}
    {day && <Link className="secondary" to={'/dashboard/classes/' + scheduleId + '/' + day}>Open class</Link>}
  </div>
}
