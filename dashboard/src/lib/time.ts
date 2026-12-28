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

export function whenText(day: string, start: string): string {
  const date = new Date(day + 'T00:00:00Z')
  const weekday = new Intl.DateTimeFormat('en-IN', { weekday: 'short', timeZone: 'UTC' }).format(date)
  const month = new Intl.DateTimeFormat('en-IN', { month: 'short', timeZone: 'UTC' }).format(date)
  return [weekday, date.getUTCDate() + ' ' + month, displayTime(start)].join(', ')
}

export function displayDate(value: string, timeZone = 'Asia/Kolkata', weekday = false): string {
  const calendarDay = /^\d{4}-\d{2}-\d{2}$/.test(value)
  const date = new Date(calendarDay ? value + 'T12:00:00Z' : value)
  const zone = calendarDay ? 'UTC' : timeZone
  const yearAt = (day: Date, tz: string) => new Intl.DateTimeFormat('en-IN', {year: 'numeric', timeZone: tz}).format(day)
  const year = yearAt(date, zone) === yearAt(new Date(), timeZone) ? undefined : 'numeric'
  return new Intl.DateTimeFormat('en-IN', {
    day: 'numeric', month: 'short', year, weekday: weekday ? 'short' : undefined, timeZone: zone,
  }).format(date)
}

const planLabels: Record<string, string> = {
  ACTIVE: 'Active', REQUESTED: 'Waiting', ENDED: 'Ended', DECLINED: 'Declined',
  AWAITING: 'Waiting', CLAIMED: 'Payment to check', RECEIVED: 'Received',
}
export function planStatus(value: string): string { return planLabels[value] ?? 'Waiting' }

const moneyLabels: Record<string, string> = {CASH: 'Cash', UPI: 'UPI', CARD: 'Card', OTHER: 'Other'}
export function paymentMethod(value: string): string { return moneyLabels[value] ?? 'Other' }
