import { displayTime } from './time';

export function whenText(day: string, start: string): string {
  const date = new Date(day + 'T00:00:00Z');
  const weekday = new Intl.DateTimeFormat('en-IN', { weekday: 'short', timeZone: 'UTC' }).format(date);
  const month = new Intl.DateTimeFormat('en-IN', { month: 'short', timeZone: 'UTC' }).format(date);
  return [weekday, date.getUTCDate() + ' ' + month, displayTime(start)].join(', ');
}

export function waLink(phone: string, text: string): string {
  return 'https://wa.me/' + phone.replace(/[^0-9]/g, '') + '?text=' + encodeURIComponent(text);
}
