"use client";
import { displayTime } from '@/lib/time';
import { whenText } from '@/lib/whatsapp';

import { TimeInput } from '@/components/time-input';


import axios from "axios";
import Link from "next/link";
import { CalendarDays, LoaderCircle } from "lucide-react";
import { FormEvent, useCallback, useEffect, useState } from "react";

import { apiBaseUrl } from "@/lib/api";
import { DemoPreviews } from "@/components/demo-previews";
import { PaymentChecking } from "@/components/payment-checking";
import { PaymentPanel } from "@/components/payment-panel";
import { PaymentTerms } from "@/components/payment-terms";
import { useHydrated } from "@/lib/use-hydrated";
import type { Availability, AvailabilitySlot, ManagedBooking } from "@/lib/types";

function requestError(error: unknown): string {
  if (axios.isAxiosError(error)) {
    return error.response?.data?.detail ?? error.response?.data?.error?.message ??
      "We could not update this booking. Please try again.";
  }
  return "We could not update this booking. Please try again.";
}

const bookingStatusLabels = {
  CONFIRMED: "Confirmed", COMPLETED: "Attended", NO_SHOW: "No-show", CANCELLED: "Cancelled",
  PENDING_PAYMENT: "Waiting for payment", PAYMENT_UNDER_REVIEW: "Payment being checked",
  EXPIRED: "Expired",
};

export function ManageClient({ token, initialBooking }: { token: string; initialBooking: ManagedBooking }) {
  const hydrated = useHydrated();
  const [booking, setBooking] = useState(initialBooking);
  const [bookingDate, setBookingDate] = useState(initialBooking.booking_date);
  const [availability, setAvailability] = useState<Availability | null>(null);
  const [availabilityState, setAvailabilityState] = useState<"loading" | "ready" | "error">("loading");
  const [selectedStart, setSelectedStart] = useState("");
  const [requestWindowIndex, setRequestWindowIndex] = useState(0);
  const [selectedBatch, setSelectedBatch] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const showDemoState = useCallback((data: ManagedBooking) => setBooking(data), []);

  async function stopUpdates() {
    if (busy) return;
    setBusy(true); setError("");
    try {
      await axios.post(`${apiBaseUrl}/manage/${encodeURIComponent(token)}/whatsapp/stop`);
      setBooking(current => ({ ...current, whatsapp_updates_enabled: false }));
      setMessage(booking.business_name + " has been asked not to message you on WhatsApp.");
    } catch (failure) { setError(requestError(failure)); }
    finally { setBusy(false); }
  }

  useEffect(() => {
    if (!booking.can_reschedule) return;
    const controller = new AbortController();
    axios.get<Availability>(
      `${apiBaseUrl}/manage/${encodeURIComponent(token)}/available-slots`,
      {
        params: { service_id: booking.service_id, date: bookingDate },
        signal: controller.signal,
      },
    ).then(({ data }) => {
      setAvailability(data);
      setAvailabilityState("ready");
    }).catch((requestFailure) => {
      if (!axios.isCancel(requestFailure)) setAvailabilityState("error");
    });
    return () => controller.abort();
  }, [booking.can_reschedule, booking.service_id, bookingDate, token]);

  function changeDate(value: string) {
    setBookingDate(value);
    setSelectedStart("");
    setSelectedBatch("");
    setRequestWindowIndex(0);
    setAvailability(null);
    setAvailabilityState("loading");
    setError("");
  }

  async function cancel() {
    if (busy) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await axios.post(`${apiBaseUrl}/manage/${encodeURIComponent(token)}/cancel`);
      setBooking((current) => ({ ...current, booking_status: "CANCELLED", can_cancel: false, can_reschedule: false, refund_due: current.refund_due || ["CLAIMED", "RECEIVED"].includes(current.advance_status ?? "") }));
      setMessage("Your booking has been cancelled.");
      try {
        const { data } = await axios.get<ManagedBooking>(apiBaseUrl + "/manage/" + encodeURIComponent(token));
        setBooking(data);
      } catch {
        setMessage("Your booking was cancelled. Refresh to see the updated details.");
      }
    } catch (requestFailure) {
      setError(requestError(requestFailure));
    } finally {
      setBusy(false);
    }
  }

  async function reschedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !selectedStart || availabilityState !== "ready") return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await axios.post(`${apiBaseUrl}/manage/${encodeURIComponent(token)}/reschedule`, {
        new_booking_date: bookingDate,
        new_start_time: selectedStart,
        new_batch_schedule_id: selectedBatch || null,
      });
      setMessage("Your booking has been rescheduled.");
      setSelectedStart("");
      try {
        const { data } = await axios.get<ManagedBooking>(`${apiBaseUrl}/manage/${encodeURIComponent(token)}`);
        setBooking(data);
        setBookingDate(data.booking_date);
      } catch {
        setMessage("Your booking was rescheduled. Refresh this page to see the updated details.");
      }
    } catch (requestFailure) {
      setError(requestError(requestFailure));
    } finally {
      setBusy(false);
    }
  }

  const slots: AvailabilitySlot[] = availability?.available_slots.filter((slot) => slot.available) ?? [];
  const requestWindow = slots[requestWindowIndex];
  const locked = !booking.can_cancel && !booking.can_reschedule;

  return (
    <div>
      <p className="text-sm font-semibold uppercase tracking-[0.16em] text-[var(--brand)]">{booking.business_name}</p>
      <h1 className="mt-3 text-3xl font-bold">Manage your booking</h1>
      <section className="mt-6 rounded-3xl border border-[var(--border)] bg-white p-6 shadow-sm">
        <h2 className="text-xl font-bold">{booking.service_title}</h2>
        {!!booking.appointment_items?.length && <ul className="mt-3 text-sm">
          {booking.appointment_items.map((item, index) => <li key={index}>{item.label} · {item.minutes} min</li>)}
        </ul>}
        <dl className="mt-4 grid grid-cols-2 gap-4 text-sm">
          <div className="col-span-2"><dt className="text-[var(--muted)]">When</dt><dd className="font-semibold">{whenText(booking.booking_date, booking.start_time)} to {displayTime(booking.end_time)}</dd></div>
          <div><dt className="text-[var(--muted)]">Status</dt><dd className="font-semibold">{bookingStatusLabels[booking.booking_status]}</dd></div>
          <div><dt className="text-[var(--muted)]">Reference</dt><dd className="font-semibold">{booking.booking_reference}</dd></div>
        </dl>
        <p className="mt-4 text-xs text-[var(--muted)]">Times shown in {booking.timezone}.</p>
        {booking.booking_status === "CONFIRMED" && <a className="mt-4 inline-block font-semibold text-[var(--brand)] underline" referrerPolicy="no-referrer" href={`${apiBaseUrl}/manage/${encodeURIComponent(token)}/calendar`}>Add to calendar (.ics)</a>}
        {booking.person_name && <p className="mt-3 break-words">For {booking.person_name}</p>}
        {!!booking.attendee_names?.length && <p className="mt-2 break-words">People: {booking.attendee_names.join(", ")}</p>}
        {booking.plan_name && <p className="mt-2 break-words">Plan: {booking.plan_name}</p>}
        <Link className="mt-3 inline-flex min-h-11 items-center font-semibold text-[var(--brand)] underline"
          href={`/${encodeURIComponent(booking.merchant_slug)}/services/${encodeURIComponent(booking.service_id)}`}>Book again</Link>
        {booking.before_visit_note && <p className="mt-3 whitespace-pre-line break-words">{booking.before_visit_note}</p>}
        {(booking.seats ?? 1) > 1 && <p className="mt-3 text-sm">All {booking.seats} seats move or cancel together.</p>}
        <p className="mt-3 text-sm text-[var(--muted)]">{booking.customer_cancellations_allowed === false ? "Customer cancellation is unavailable. You can reschedule before the applicable cutoff, or contact the business for help." : booking.change_cutoff_hours != null
          ? `You can cancel or reschedule only when more than ${booking.change_cutoff_hours} hours remain. At or after the cutoff, contact the business.`
          : "Your original service change policy applies. Contact the business when self-service changes are unavailable."}</p>
        {Number(booking.amount_to_pay) > 0 && booking.advance_status !== "PAY_AT_VENUE" &&
          !["CANCELLED", "EXPIRED"].includes(booking.booking_status) &&
          <PaymentTerms business={booking.business_name} amount={Number(booking.amount_to_pay)}
            rule={booking.advance_rule} hours={booking.advance_refund_hours} cutoff={booking.change_cutoff_hours}
            cancellationAllowed={booking.customer_cancellations_allowed} />}
        {booking.refund_due && <p className="mt-3 text-sm">{booking.refund_message ||
          "Contact the business to check your refund."}</p>}
      </section>

      {booking.booking_status === "PENDING_PAYMENT" && booking.payment && booking.hold_expires_at && <PaymentPanel payment={booking.payment} expiresAt={booking.hold_expires_at} serverNow={booking.server_now} token={token} business={booking.business_name}
        onClaimed={() => setBooking({ ...booking, booking_status: "PAYMENT_UNDER_REVIEW", advance_status: "CLAIMED", payment: null })} />}
      {booking.booking_status === "PAYMENT_UNDER_REVIEW" && <PaymentChecking business={booking.business_name} phone={booking.business_phone}
        vertical={booking.business_vertical} service={booking.service_title} day={booking.booking_date} start={booking.start_time}
        name={booking.customer_name} amount={booking.amount_to_pay} reference={booking.booking_reference} />}
      {initialBooking.demo_previews && <DemoPreviews<ManagedBooking> token={token} initial={initialBooking.demo_previews}
        version={[booking.booking_status, booking.booking_date, booking.start_time].join()} onUpdate={showDemoState} />}
      {booking.refund_resolution === "retained" && <p>Advance retained under the cancellation policy you accepted.</p>}
      {booking.booking_status === "EXPIRED" && <p className="mt-4">This hold expired. Do not pay; contact the business if you already paid.</p>}

      {!booking.demo_previews && booking.whatsapp_updates_enabled && <button type="button" disabled={!hydrated || busy} onClick={() => void stopUpdates()} className="mt-5 rounded-xl border border-[var(--border)] px-4 py-3 font-semibold">Stop WhatsApp messages from {booking.business_name}</button>}
      {message && <p role="status" className="mt-5 rounded-2xl border border-[var(--brand)]/30 bg-[var(--brand-soft)] p-4 text-[var(--brand)]">{message}</p>}
      {error && <p role="alert" className="mt-5 rounded-2xl border border-red-200 bg-red-50 p-4 text-red-700">{error}</p>}

      {locked && booking.booking_status === "CONFIRMED" && (
        <p className="mt-6 rounded-2xl bg-[#fff7e8] p-5 text-[#7b5717]">Changes are locked this close to the appointment. Please contact the business.</p>
      )}
      {booking.booking_status === "CANCELLED" && <p className="mt-6">This booking is cancelled.</p>}

      {booking.can_reschedule && (
        <form onSubmit={reschedule} className="mt-7 rounded-3xl border border-[var(--border)] bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-xl font-bold"><CalendarDays size={20} />Choose a new time</h2>
          <label className="mt-5 block text-sm font-semibold">Date
            <input type="date" required disabled={!hydrated} max={booking.booking_window_end ?? undefined} value={bookingDate} onChange={(event) => changeDate(event.target.value)} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-4" />
          </label>
          {availabilityState === "loading" && <p className="mt-4 flex items-center gap-2 text-sm text-[var(--muted)]"><LoaderCircle size={17} className="animate-spin" />Checking availability…</p>}
          {availabilityState === "error" && <p role="alert" className="mt-4 text-sm text-red-700">Availability could not be loaded. Try another date.</p>}
          {availabilityState === "ready" && slots.length === 0 && <p className="mt-4 text-sm text-[var(--muted)]">No times left on this date. Please choose another date.</p>}
          {availabilityState === "ready" && booking.booking_mode === "CUSTOM_ORDER" && requestWindow ? (
            <>
              {slots.length > 1 && <label className="mt-5 block text-sm font-semibold">Available time window
                <select aria-label="Available time window" disabled={!hydrated} value={requestWindowIndex}
                  onChange={event => { setRequestWindowIndex(Number(event.target.value)); setSelectedStart(""); }}
                  className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-4">
                  {slots.map((slot, index) => <option key={slot.start_time} value={index}>
                    {displayTime(slot.start_time)}–{displayTime(slot.latest_start_time ?? slot.end_time)}
                  </option>)}
                </select>
              </label>}
              <label className="mt-5 block text-sm font-semibold">New start time
                <TimeInput aria-label="New start time" required disabled={!hydrated} min={requestWindow.start_time}
                  max={requestWindow.latest_start_time ?? requestWindow.end_time} value={selectedStart}
                  onChange={(event) => setSelectedStart(event.target.value)}
                  className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-4" />
              </label>
            </>
          ) : availabilityState === "ready" && slots.length > 0 ? (
            <div className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-3" role="group" aria-label="Available times">
              {slots.map((slot) => (
                <button key={`${slot.start_time}-${slot.batch_schedule_id ?? ""}`} type="button" disabled={!hydrated} aria-pressed={selectedStart === slot.start_time.slice(0, 5) && selectedBatch === (slot.batch_schedule_id ?? "")} onClick={() => { setSelectedStart(slot.start_time.slice(0, 5)); setSelectedBatch(slot.batch_schedule_id ?? ""); }} className={`rounded-xl border px-3 py-3 text-sm font-semibold ${selectedStart === slot.start_time.slice(0, 5) && selectedBatch === (slot.batch_schedule_id ?? "") ? "border-[var(--brand)] bg-[var(--brand-soft)]" : "border-[var(--border)]"}`}>
                  {displayTime(slot.start_time)}{slot.teacher_name ? ` · ${slot.teacher_name}` : ""}
                </button>
              ))}
            </div>
          ) : null}
          <button type="submit" disabled={!hydrated || !selectedStart || busy || availabilityState !== "ready"} className="mt-5 w-full rounded-xl bg-[var(--brand)] px-5 py-3 font-bold text-white disabled:opacity-50">
            {busy ? "Saving…" : "Reschedule booking"}
          </button>
        </form>
      )}

      {booking.can_cancel && (
        <section className="mt-7 rounded-3xl border border-[var(--border)] bg-white p-6 shadow-sm">
          <h2 className="text-xl font-bold">Need to cancel?</h2>
          <button type="button" onClick={() => void cancel()} disabled={!hydrated || busy} className="mt-4 rounded-xl border border-red-300 px-5 py-3 font-semibold text-red-700 disabled:opacity-50">
            {busy ? "Please wait…" : "Cancel booking"}
          </button>
        </section>
      )}
    </div>
  );
}
