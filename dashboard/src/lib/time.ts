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
