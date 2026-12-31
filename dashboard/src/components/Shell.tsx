import {
  ArrowLeft, CalendarCheck, CalendarDays, CalendarRange, CircleHelp, CreditCard, Download,
  Clock, Image, Link as LinkIcon, LogOut, Menu, MessageCircle, Plus, Settings, Store, Users, type LucideIcon,
} from 'lucide-react'
import { useCallback, useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'

import { errorMessage } from '../lib/api'
import { businessWords } from '../lib/business-types'
import { useOnline } from '../lib/connection'
import { useInstall } from '../lib/install'
import { QuickAddContext, type QuickAddSeed } from '../lib/quick-add'
import { useSession } from '../lib/session'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import type { Service, Staff } from '../lib/types'
import { ConfirmProvider } from './ConfirmProvider'
import { HelpButton } from './HelpButton'
import { InstallPanel } from './InstallPanel'
import { PinProvider } from './PinProvider'
import { QuickAdd } from './QuickAdd'
import { Sheet } from './Sheet'

const base = '/dashboard'
const links = {
  today: { to: base, label: 'Today', icon: CalendarCheck, end: true },
  bookings: { to: base + '/bookings', label: 'Bookings', icon: CalendarDays },
  clients: { to: base + '/clients', label: 'Clients', icon: Users },
  more: { to: base + '/more', label: 'More', icon: Menu },
  services: { to: base + '/services', label: 'Services and staff', icon: Store },
  blockTime: { to: base + '/block-time', label: 'Block time', icon: CalendarRange },
  staffHours: { to: base + '/staff-hours', label: 'Staff hours', icon: Clock },
  timetable: { to: base + '/schedules', label: 'Class timetable', icon: CalendarRange },
  share: { to: base + '/share', label: 'Share', icon: LinkIcon },
  photos: { to: base + '/settings#photos', label: 'Photos', icon: Image },
  followUp: { to: base + '/follow-up', label: 'Follow up', icon: CalendarCheck },
  plans: { to: base + '/plans', label: 'Plans', icon: CreditCard },
  questions: { to: base + '/questions', label: 'Questions', icon: CircleHelp },
  instagram: { to: base + '/instagram', label: 'Instagram auto DM', icon: MessageCircle },
  settings: { to: base + '/settings', label: 'Settings', icon: Settings },
  money: { to: base + '/money', label: 'Money', icon: CreditCard },
  billing: { to: base + '/billing', label: 'Billing', icon: CreditCard },
}

type NavItem = { to: string; label: string; icon: LucideIcon; end?: boolean }

function NavigationLink({ item }: { item: NavItem }) {
  const Icon = item.icon
  const className = ({ isActive }: { isActive: boolean }) =>
    'owner-nav-link ' + (isActive ? 'owner-nav-link-active' : '')
  return <NavLink className={className} end={item.end} to={item.to}>
    <Icon size={20} aria-hidden="true"/><span>{item.label}</span>
  </NavLink>
}

export function MorePage() {
  const session = useSession()
  const q = useDashboardQuery<Service[]>(session.merchant?.settings_pin_set ? '/merchants/me/quick-services' : '/services', {}, !session.merchant?.billing?.locked)
  const staff = useDashboardQuery<Pick<Staff, 'id' | 'is_active'>[]>(session.merchant?.settings_pin_set ? '/merchants/me/quick-staff' : '/staff', {}, !session.merchant?.billing?.locked)
  const [install, setInstall] = useState(false)
  const [err, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  const hasClasses = q.data?.some(service => service.is_active && service.booking_mode === 'BATCH')
  const hasStaff = staff.data?.some(member => member.is_active !== false)
  const options = [
    links.followUp, links.plans, links.services, ...(hasStaff ? [links.staffHours] : []), ...(hasClasses ? [links.timetable] : []),
    links.blockTime, links.share, ...(session.merchant?.instagram_dm_allowed ? [links.instagram] : []), links.questions, links.photos, links.money, links.settings, links.billing,
  ].filter(item => !session.merchant?.billing?.locked || item === links.billing)
  async function signOut() {
    if (busy) return
    setBusy(true)
    try { await session.logout(); navigate('/login', { replace: true }) }
    catch (error) { setError(errorMessage(error)) }
    finally { setBusy(false) }
  }
  return <section className="panel mx-auto max-w-xl">
    <h1 className="text-2xl font-bold">More</h1>
    <ul className="mt-3 divide-y divide-[#dce4df]">
      {options.map(({to, label, icon: Icon}) => <li key={to}><Link className="owner-more-row" to={to}><Icon size={20}/>{label}</Link></li>)}
      <li><button className="owner-more-row" onClick={() => setInstall(true)}><Download size={20}/>Add to home screen</button></li>
      <li><button className="owner-more-row" disabled={busy} onClick={() => void signOut()}><LogOut size={20}/>{busy ? 'Signing out…' : 'Sign out'}</button></li>
    </ul>
    {err && <p role="alert" className="text-red-700">{err}</p>}
    {install && <InstallPanel onClose={() => setInstall(false)}/>}
  </section>
}

function Frame({ children }: { children: ReactNode }) {
  const { merchant, reload } = useSession()
  const billing = merchant?.billing
  const words = businessWords(merchant?.business_vertical)
  const bookingsLink = { ...links.bookings, label: words.bookings }
  const clientsLink = { ...links.clients, label: words.clients }
  const location = useLocation()
  const [add, setAdd] = useState<QuickAddSeed | true>()
  const [install, setInstall] = useState(false)
  const [hideInstall, setHideInstall] = useState(() => localStorage.getItem('typein.install-card-dismissed') === 'yes')
  const online = useOnline()
  const { installed } = useInstall()
  const openAdd = useCallback((seed?: QuickAddSeed) => setAdd(seed ?? true), [])
  const today = location.pathname === base || location.pathname === base + '/'
  const isBilling = location.pathname.startsWith(base + '/billing')
  const isMore = location.pathname === links.more.to
  const helpPage = billing?.locked && !isBilling && !isMore ? 'Account locked' : undefined
  const included = [bookingsLink, clientsLink, ...Object.values(links)].find(link => link.to === location.pathname)
  const nested = [
    [base + '/clients/import', 'Import from Excel', links.clients.to],
    [base + '/setup', 'Finish setting up', links.settings.to],
    [base + '/classes/', 'Class attendance', links.timetable.to],
    [base + '/bookings/', 'Booking', links.bookings.to],
    [base + '/clients/', 'Client', links.clients.to],
    [base + '/plans/', 'Plan', links.plans.to],
  ].find(([route]) => location.pathname === route || (route.endsWith('/') && location.pathname.startsWith(route)))
  const date = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeZone: merchant?.timezone }).format()

  return <QuickAddContext.Provider value={openAdd}>
    <div className="min-h-svh bg-[#f4f7f5] lg:grid lg:grid-cols-[clamp(250px,15.625rem,34vw)_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-svh flex-col bg-[#123c2d] p-6 text-white lg:flex">
        <div className="flex items-center gap-3 font-bold"><img src="/favicon.svg" alt="" width="40" height="40"/>typein</div>
        <button className="primary mt-6 w-full shrink-0" disabled={!online || billing?.locked} onClick={() => openAdd()}><Plus size={20}/>Quick add</button>
        <nav className="owner-desktop-nav mt-6 min-h-0 flex-1 space-y-2 overflow-y-auto" aria-label="Dashboard">
          {[links.today, bookingsLink, clientsLink, links.followUp, links.plans,
            { ...links.share, label: 'Store' }, links.money, links.settings, links.billing, links.more]
            .map(item => <NavigationLink key={item.to} item={item}/>)}
        </nav>
        <div className="shrink-0 pt-3"><HelpButton page={helpPage} className="help-button-dark"/></div>
      </aside>
      <header className="flex h-14 items-center gap-2 bg-[#123c2d] px-4 text-white lg:hidden">
        {nested && <Link to={nested[2]} className="grid min-h-11 min-w-11 place-items-center" aria-label="Back"><ArrowLeft size={21}/></Link>}
        <div className="min-w-0 flex-1">
          <p className="truncate font-bold">{today ? 'Today' : included?.label ?? nested?.[1]}</p>
          {today && <p className="truncate text-[13px] text-[#dce4df]">{merchant?.business_name} · {date}</p>}
        </div>
        <HelpButton page={helpPage} className="help-button-dark shrink-0"/>
      </header>
      <main className="owner-main min-w-0 p-4 sm:p-6 lg:p-10">
        {!online && <p role="status" className="mb-4 rounded-xl bg-[#fff8e9] p-3 text-[#614819]">No internet. Saving is paused.</p>}
        {!billing && !isBilling && <section role="alert" className="panel"><h1>Account status unavailable</h1><button className="secondary mt-3" onClick={() => void reload()}>Try again</button></section>}
        {billing?.effective_status === 'trialing' && billing.days_left <= 10 && <div role="status" className="mb-6 rounded-2xl border border-[#e6cf9b] bg-[#fff8e9] p-4 text-sm text-[#614819]">Your free trial has {billing.days_left} {billing.days_left === 1 ? 'day' : 'days'} left. <NavLink className="font-bold underline" to={links.billing.to}>View billing</NavLink></div>}
        {billing?.locked && !isBilling && !isMore && <section className="panel max-w-xl">
          <h1 className="text-2xl font-bold text-[#123c2d]">Your account needs a subscription</h1>
          <p className="mt-3">Booking setup is paused because your trial or subscription is no longer active. Your existing customer management links remain available.</p>
          <NavLink to={links.billing.to} className="primary mt-6">Subscribe</NavLink>
        </section>}
        {(isBilling || isMore || (billing && !billing.locked)) && <>
          {children}
          {today && !installed && !hideInstall && <aside className="panel mx-auto mt-6 max-w-5xl">
            <h2>Add to home screen</h2>
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              <button className="primary" onClick={() => setInstall(true)}>Add to home screen</button>
              <button className="secondary" onClick={() => { localStorage.setItem('typein.install-card-dismissed', 'yes'); setHideInstall(true) }}>Close</button>
            </div>
          </aside>}
        </>}
      </main>
      <nav className="owner-bottom-nav lg:hidden" aria-label="Dashboard">
        <NavigationLink item={links.today}/>
        <NavigationLink item={bookingsLink}/>
        <button type="button" className="owner-quick-add" aria-label="Quick add" disabled={!online || !billing || billing.locked} onClick={() => openAdd()}><Plus size={27} aria-hidden="true"/></button>
        <NavigationLink item={clientsLink}/>
        <NavigationLink item={links.more}/>
      </nav>
      {add && billing && !billing.locked && <Sheet title="Quick add" onClose={() => setAdd(undefined)}>
        <QuickAdd seed={add === true ? undefined : add} onClose={() => setAdd(undefined)}/>
      </Sheet>}
      {install && <InstallPanel onClose={() => setInstall(false)}/>}
    </div>
  </QuickAddContext.Provider>
}

export function Shell({ children }: { children: ReactNode }) {
  return <ConfirmProvider><PinProvider><Frame>{children}</Frame></PinProvider></ConfirmProvider>
}
