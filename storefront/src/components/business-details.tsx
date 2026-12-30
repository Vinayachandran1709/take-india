import { displayTime } from '@/lib/time';
import { directions } from "@/lib/merchant-page";
import type { Storefront } from "@/lib/types";

function dailyHours(day: Storefront["hours"][number]) {
  if (day.is_closed || !day.open_time || !day.close_time) return "Closed";
  return [{ start: day.open_time, end: day.close_time }, ...(day.additional_windows ?? [])]
    .map(({ start, end }) => `${displayTime(start)}–${displayTime(end)}`).join(", ");
}

export function BusinessDetails({ storefront }: { storefront: Storefront }) {
  const m = storefront.merchant;
  const map = directions(m);
  const days = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  return <section className="mt-10 grid gap-6 rounded-3xl border border-[var(--border)] bg-white p-6 sm:grid-cols-2">
    <div><h2 className="text-lg font-bold">Visit and contact</h2>
      {(m.address || m.area || m.city) && <p className="mt-3 whitespace-pre-line text-sm leading-6">{m.address}{m.area && <><br />{m.area}</>}{m.city && <><br />{m.city}</>}</p>}
      {map && <a className="mt-3 inline-block font-semibold text-[var(--brand)] underline" href={map} target="_blank" rel="noopener noreferrer">Open directions in Maps</a>}
      <h3 className="mt-5 font-bold">Booking changes</h3><p className="mt-2 text-sm leading-6 text-[var(--muted)]">{m.customer_cancellations_allowed === false ? "Customer cancellation is unavailable. Rescheduling is subject to the applicable cutoff and availability; contact the business for help." : m.change_cutoff_hours == null ? "Each service has its own change policy. Check it before booking." : `Customers may cancel or reschedule only when more than ${m.change_cutoff_hours} hours remain. At the cutoff or later, contact the owner.`} The business checks each payment and returns money directly when it is due.</p>
    </div><div><h2 className="text-lg font-bold">Business hours</h2><p className="mt-2 text-xs text-[var(--muted)]">Times in {m.timezone}. Class times and one-off availability may differ.</p>
      {(storefront.hours ?? []).length ? <dl className="mt-3 space-y-2 text-sm">{storefront.hours.map(day => <div className="flex justify-between gap-4" key={day.day_of_week}><dt>{days[day.day_of_week]}</dt><dd className="text-right">{dailyHours(day)}</dd></div>)}</dl> : <p className="mt-3 text-sm">Contact the business for opening hours.</p>}
    </div></section>;
}

export function BusinessActions({ merchant, bookHref }: { merchant: Storefront["merchant"]; bookHref: string }) {
  const phone = merchant.phone_number?.replace(/[^0-9+]/g, "");
  const map = directions(merchant);
  return <nav aria-label="Contact and booking" className="fixed inset-x-0 bottom-0 z-20 flex flex-wrap justify-center gap-1.5 sm:gap-2 border-t border-[var(--border)] bg-white px-2 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] text-sm font-semibold">
    {merchant.accepting_bookings && <a className="rounded-xl bg-[var(--brand)] px-3 py-3 sm:px-4 text-white" href={bookHref}>Book</a>}
    {phone && <><a className="rounded-xl border border-[var(--border)] px-3 py-3 sm:px-4" href={`https://wa.me/${phone.replace(/\D/g, "")}`} target="_blank" rel="noopener noreferrer">WhatsApp</a><a className="rounded-xl border border-[var(--border)] px-3 py-3 sm:px-4" href={`tel:${phone}`}>Call</a></>}
    {map && <a className="rounded-xl border border-[var(--border)] px-3 py-3 sm:px-4" href={map} target="_blank" rel="noopener noreferrer">Directions</a>}
  </nav>;
}
