import { Link } from 'react-router-dom'
import { MessagesToSend } from '../components/MessagesToSend'
import { displayTime } from '../lib/time'
import { CalendarDays, RefreshCw } from 'lucide-react'
import { useSession } from '../lib/session'
import { useDashboardQuery } from '../lib/useDashboardQuery'
import type { AgendaBooking, AgendaResponse } from '../lib/types'

function dayLabel(value: string): string {
  return new Date(`${value}T12:00:00`).toLocaleDateString('en-IN', {
    weekday: 'long', day: 'numeric', month: 'long',
  })
}

export function AgendaPage() {
  const { merchant } = useSession()
  const { data: reviews, reload: reloadReviews } = useDashboardQuery<{total:number}>('/merchants/me/bookings', { period:'all', booking_status:'PAYMENT_UNDER_REVIEW', limit:1 })
  const { data: agenda, refreshing, error, reload: refresh } = useDashboardQuery<AgendaResponse>('/merchants/me/agenda')

  return (
    <div className="mx-auto max-w-5xl">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-sm font-semibold uppercase tracking-[0.18em] text-[#176848]">Bookings</p>
          <h1 className="mt-2 text-3xl font-bold tracking-tight">Daily agenda</h1>
          <p className="mt-2 text-[#68756e]">Bookings and payment reviews for today and tomorrow.</p>
        </div>
        <button type="button" onClick={() => { refresh(); reloadReviews() }} disabled={refreshing} className="secondary">
          <RefreshCw size={17} /> Refresh
        </button>
      </div>

      {merchant && !merchant.alert_phone_verified && <div className="mt-5 rounded-xl bg-[#fff8e9] p-4 text-sm text-[#614819]">
        <p>Booking alerts are going to your email. Confirm your WhatsApp number to get them on WhatsApp.</p>
        <Link className="inline-flex min-h-11 items-center underline" to="/dashboard/settings#alerts">Confirm now</Link>
      </div>}
      {!!reviews?.total && <Link className="mt-5 block rounded-xl bg-amber-100 p-4 font-bold text-amber-950" to="/dashboard/bookings?review=1">Unverified UPI · {reviews.total} awaiting verification across all dates. Review now</Link>}
      {!agenda && !error && <div role="status" aria-label="Loading bookings" className="panel mt-8 h-48 animate-pulse" />}
      {error && <p role="alert" className="mt-8 rounded-xl bg-red-50 p-4 text-red-700">{error}</p>}

      <MessagesToSend />
      {agenda && [agenda.today, agenda.tomorrow].map((day) => {
        const bookings: AgendaBooking[] = agenda.bookings.filter((item) => item.booking_date === day)
        return (
          <section key={day} className="panel mt-8">
            <h2 className="flex items-center gap-2 text-xl font-bold">
              <CalendarDays size={20} />{dayLabel(day)}{day === agenda.today ? ' · Today' : ' · Tomorrow'}
            </h2>
            {bookings.length === 0 ? (
              <p className="mt-5 text-[#68756e]">No confirmed bookings.</p>
            ) : (
              <ol className="mt-5 divide-y divide-[#dce4df]">
                {bookings.map((booking) => (
                  <li key={booking.booking_reference} className="grid gap-2 py-4 sm:grid-cols-[8rem_1fr]">
                    <time className="font-bold text-[#176848]">{displayTime(booking.start_time)}–{displayTime(booking.end_time)}</time>
                    <div>
                      {booking.staff_name && <p>Staff · {booking.staff_name}</p>}
                      {booking.advance_status === 'CLAIMED' && <Link className="block bg-amber-100 p-2 font-bold" to={"/dashboard/bookings/" + booking.id}>Unverified UPI · Review in Bookings</Link>}
                      {booking.has_answers && <Link className="underline" to={"/dashboard/bookings/" + booking.id}>View intake answers in Bookings</Link>}
                      <Link className="font-semibold underline" to={"/dashboard/bookings/" + booking.id}>{booking.service_title}</Link>
                      <p className="mt-1 text-sm">{booking.customer_name} · {booking.customer_phone}</p>
                      <p className="mt-1 text-xs text-[#68756e]">{booking.booking_reference}</p>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </section>
        )
      })}
    </div>
  )
}
