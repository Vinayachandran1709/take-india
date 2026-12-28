/** Presentation only: APIs, stored values and calendar exports remain HH:MM. */
export function displayTime(value: string): string {
  const match = /^(\d{2}):(\d{2})(?::\d{2})?$/.exec(value)
  if (!match || Number(match[1]) > 23 || Number(match[2]) > 59) return value
  const hour = Number(match[1])
  return `${hour % 12 || 12}:${match[2]} ${hour < 12 ? 'AM' : 'PM'}`
}

export function canonicalTime(hour: string, minute: string, period: string): string {
  if (!/^(?:0?[1-9]|1[0-2])$/.test(hour) || !/^\d{2}$/.test(minute) || Number(minute) > 59 || !['AM', 'PM'].includes(period)) return ''
  return `${String(Number(hour) % 12 + (period === 'PM' ? 12 : 0)).padStart(2, '0')}:${minute}`
}

export function displayDate(value: string, businessDay: string, weekday = false): string {
  const date = new Date(value + 'T12:00:00Z')
  return new Intl.DateTimeFormat('en-IN', {
    day: 'numeric', month: 'short',
    year: value.slice(0, 4) === businessDay.slice(0, 4) ? undefined : 'numeric',
    weekday: weekday ? 'short' : undefined, timeZone: 'UTC',
  }).format(date)
}

const planLabels: Record<string, string> = {
  ACTIVE: 'Active', REQUESTED: 'Waiting', ENDED: 'Ended', DECLINED: 'Declined',
  AWAITING: 'Waiting', CLAIMED: 'Payment to check', RECEIVED: 'Received',
}
export function planStatus(value: string): string { return planLabels[value] ?? 'Waiting' }
