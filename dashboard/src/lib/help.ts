/** Page names for the Help message. They never contain an id, a link or a client. */
const pages: [string, string][] = [
  ['/login', 'Sign in'], ['/signup', 'Create account'], ['/forgot-password', 'Forgot password'],
  ['/reset-password', 'New password'], ['/verify-email', 'Confirm email'], ['/onboarding', 'Set up'],
  ['/dashboard/agenda', 'Agenda'], ['/dashboard/bookings/', 'Booking'], ['/dashboard/bookings', 'Bookings'],
  ['/dashboard/classes/', 'Class attendance'], ['/dashboard/clients/import', 'Import clients'],
  ['/dashboard/clients/', 'Client'], ['/dashboard/clients', 'Clients'], ['/dashboard/more', 'More'],
  ['/dashboard/money', 'Money'], ['/dashboard/services', 'Services and staff'],
  ['/dashboard/staff-hours', 'Staff hours'], ['/dashboard/follow-up', 'Follow up'],
  ['/dashboard/plans/', 'Plan'], ['/dashboard/plans', 'Plans'], ['/dashboard/questions', 'Questions'],
  ['/dashboard/instagram', 'Instagram auto DM'], ['/dashboard/setup', 'Finish setting up'], ['/dashboard/settings', 'Settings'],
  ['/dashboard/block-time', 'Block time'], ['/dashboard/schedules', 'Class timetable'],
  ['/dashboard/share', 'Share'], ['/dashboard/billing', 'Billing'], ['/dashboard', 'Today'],
]

export function pageName(path: string): string {
  return pages.find(([start]) => path === start || (start.endsWith('/') && path.startsWith(start)))?.[1] ?? 'typein'
}

export function helpLink(page: string, business?: string | null): string {
  const text = 'Hi, I need help with typein.' + (business ? ` Business: ${business}.` : '') + ` Page: ${page}.`
  return 'https://wa.me/918610958827?text=' + encodeURIComponent(text)
}
