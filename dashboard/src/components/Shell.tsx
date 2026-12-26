import { CircleHelp, CalendarRange, CreditCard, LayoutDashboard, LogOut, Settings, Sparkles, Store, Users, List } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'

import { errorMessage } from '../lib/api'
import { useSession } from '../lib/session'

const links = [
  { to: '/dashboard', label: 'Agenda', icon: LayoutDashboard, end: true },
  { to: '/dashboard/bookings', label: 'Bookings', icon: List },
  { to: '/dashboard/customers', label: 'Customers', icon: Users },
  { to: '/dashboard/services', label: 'Services', icon: Store },
  { to: '/dashboard/schedules', label: 'Schedules', icon: CalendarRange },
  { to: '/dashboard/questions', label: 'Questions', icon: CircleHelp },
  { to: '/dashboard/settings', label: 'Settings', icon: Settings },
  { to: '/dashboard/billing', label: 'Billing', icon: CreditCard },
]

export function Shell({ children }: { children: ReactNode }) {
  const session = useSession()
  const [signOutError, setSignOutError] = useState('')
  const navigate = useNavigate()
  const location = useLocation()
  // ProtectedRoute has already verified this merchant and its billing summary.
  const billing = session.merchant?.billing

  const signOut = async () => {
    try { await session.logout(); navigate('/login') }
    catch (error) { setSignOutError(errorMessage(error)) }
  }
  const isBilling = location.pathname.startsWith('/dashboard/billing')
  return (
    <div className="min-h-svh bg-[#f4f7f5] lg:grid lg:grid-cols-[250px_1fr]">
      <aside className="border-b border-[#dce4df] bg-[#123c2d] p-4 text-white lg:min-h-svh lg:border-b-0 lg:p-6">
        <div className="flex items-center justify-between lg:block">
          <div className="flex items-center gap-3 font-bold"><span className="grid size-10 place-items-center rounded-xl bg-[#f2a92f] text-[#123c2d]"><Sparkles size={19} /></span>typein</div>
          <button onClick={signOut} className="rounded-xl p-2 text-[#b9d4c7] hover:bg-white/10 lg:hidden" aria-label="Sign out"><LogOut size={19} /></button>
        </div>
        <nav className="mt-4 flex flex-wrap gap-2 lg:mt-10 lg:block lg:space-y-2" aria-label="Dashboard">
          {links.map(({ to, label, icon: Icon, end }) => <NavLink key={to} to={to} end={end} className={({ isActive }) => `flex min-h-11 shrink-0 items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold transition ${isActive ? 'bg-white text-[#123c2d]' : 'text-[#c8ded3] hover:bg-white/10'}`}><Icon size={18} />{label}</NavLink>)}
        </nav>
        <button onClick={signOut} className="mt-10 hidden w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold text-[#c8ded3] hover:bg-white/10 lg:flex"><LogOut size={18} /> Sign out</button>
      </aside>
      <main className="min-w-0 p-5 sm:p-8 lg:p-10">
        {signOutError && <p role="alert" className="mb-4 text-red-700">Sign out did not finish: {signOutError}</p>}
        {!billing && !isBilling && <section role="alert" className="panel"><h1>Account status unavailable</h1><button className="secondary mt-3" onClick={() => void session.reload()}>Try again</button></section>}
        {billing?.effective_status === 'trialing' && billing.days_left <= 10 && <div role="status" className="mb-6 rounded-2xl border border-[#e6cf9b] bg-[#fff8e9] p-4 text-sm text-[#614819]">Your free trial has {billing.days_left} {billing.days_left === 1 ? 'day' : 'days'} left. <NavLink className="font-bold underline" to="/dashboard/billing">View billing</NavLink></div>}
        {billing?.locked && !isBilling && <section className="max-w-xl rounded-3xl border border-[#dce4df] bg-white p-8 shadow-sm"><h1 className="text-2xl font-bold text-[#123c2d]">Your account needs a subscription</h1><p className="mt-3 text-[#456254]">Booking setup is paused because your trial or subscription is no longer active. Your existing customer management links remain available.</p><NavLink to="/dashboard/billing" className="mt-6 inline-block rounded-xl bg-[#166b4a] px-5 py-3 font-bold text-white">Subscribe</NavLink></section>}
        {(isBilling || (billing && !billing.locked)) && children}
      </main>
    </div>
  )
}
