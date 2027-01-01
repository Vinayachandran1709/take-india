"use client";
import { displayTime } from "@/lib/time";
import { useHydrated } from "@/lib/use-hydrated";
import { waLink, whenText } from "@/lib/whatsapp";
import { TimeInput } from '@/components/time-input';


import axios from "axios";
import { CalendarDays, CheckCircle2, Clock3, LoaderCircle, Users } from "lucide-react";
import Link from "next/link";
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { apiBaseUrl } from "@/lib/api";
import { DEMO_CUSTOMER } from "@/lib/demo";
import { DemoPreviews } from "@/components/demo-previews";
import { PaymentChecking } from "@/components/payment-checking";
import { PaymentPanel } from "@/components/payment-panel";
import { PaymentTerms, paymentChoice } from "@/components/payment-terms";
import { BookingVerification } from "@/components/booking-verification";
import { AppointmentOptions, type AppointmentSelection } from "@/components/appointment-options";
import type {
  Availability,
  AvailabilitySlot,
  BookingResult,
  ManagedBooking,
  Service,
} from "@/lib/types";

type ApiError = { error?: { code?: string; message?: string } };

function shortTime(value: string): string {
  return displayTime(value);
}

export function BookingForm({ demo = false, advanceRule, refundHours, cutoff, cancellationAllowed, slug, service, otherServices = [], businessName, businessPhone, businessVertical, minDate, maxDate, initialDate, initialSession, initialSelection, initialStaff, privatePlan }: { demo?: boolean; advanceRule?: "KEEP" | "REFUND_UNTIL" | null; refundHours?: number | null; cutoff?: number | null; cancellationAllowed?: boolean; slug: string; service: Service; otherServices?: Service[]; businessName: string; businessPhone?: string | null; businessVertical?: string | null; minDate: string; maxDate?: string | null; initialDate: string; initialSession: string; initialSelection?: AppointmentSelection; initialStaff?: string; privatePlan?: { token: string; name: string; phone: string } }) {
  const hydrated = useHydrated();
  const [copyStatus, setCopyStatus] = useState("");
  const [selection, setSelection] = useState<AppointmentSelection>(initialSelection ?? { variant_id: null, add_on_ids: [], additional_service_ids: [] });
  const [useDemo, setUseDemo] = useState(false);
  const [bookingDate, setBookingDate] = useState(initialDate);
  const [availability, setAvailability] = useState<Availability | null>(null);
  const [availabilityState, setAvailabilityState] = useState<"loading" | "ready" | "error">(
    initialDate ? "loading" : "ready",
  );
  const [selectedSlot, setSelectedSlot] = useState<AvailabilitySlot | null>(null);
  const [staffId, setStaffId] = useState("");
  const [customStart, setCustomStart] = useState("");
  const [customEnd, setCustomEnd] = useState("");
  const [name, setName] = useState(demo ? DEMO_CUSTOMER.name : privatePlan?.name ?? "");
  const [someoneElse, setSomeoneElse] = useState(false);
  const [personName, setPersonName] = useState("");
  const [seats, setSeats] = useState(1);
  const [guests, setGuests] = useState<string[]>([]);
  const clinic = businessVertical === "BEAUTY_CLINIC" || businessVertical === "HEALTH_WELLNESS";
  const pet = businessVertical === "PET_GROOMING";
  const [phone, setPhone] = useState(demo ? DEMO_CUSTOMER.phone : privatePlan?.phone ?? "");
  const [note,setNote] = useState("");
  const [remember, setRemember] = useState(false);
  const [verification, setVerification] = useState("");
  const [verificationAttempt, setVerificationAttempt] = useState(0);
  const [agreed,setAgreed] = useState(false);
  const [offers, setOffers] = useState(false);
  const whatsappConsent = true; // Explicitly disclosed booking-submit opt-in; never inferred from phone.
  const [responses, setResponses] = useState<Record<string, string | boolean>>({});
  const [submitting, setSubmitting] = useState(false);
  // The same choices keep the same id, so pressing again after a lost reply cannot book twice.
  const sent = useRef({ choices: "", id: "" });
  const [error, setError] = useState("");
  const [result, setResult] = useState<BookingResult | null>(null);
  const intakeFields = service.custom_fields.filter(field => !(field.field_type === "TEXT" && /^(?:note:\s*)?anything we should know\??$/i.test(field.field_label.trim())));

  useEffect(() => {
    if (privatePlan || demo) return;
    let cancelled = false;
    Promise.resolve().then(() => {
      if (cancelled) return;
      try {
        const saved = JSON.parse(localStorage.getItem(`typein:booking:${slug}`) ?? "null");
        if (saved && typeof saved.name === "string" && saved.name.length <= 160 && typeof saved.phone === "string" && saved.phone.length <= 40) {
          setName(saved.name); setPhone(saved.phone); setRemember(true);
        }
      } catch { /* Storage denial must not block booking. */ }
    });
    return () => { cancelled = true; };
  }, [slug, privatePlan, demo]);

  const showDemoState = useCallback((data: ManagedBooking) => setResult(current => current && {
    ...current, booking_status: data.booking_status as BookingResult["booking_status"],
  }), []);

  useEffect(() => {
    if (!bookingDate) return;
    const controller = new AbortController();
    axios
      .get<Availability>(`${apiBaseUrl}/storefront/${encodeURIComponent(slug)}/available-slots`, {
        params: { service_id: service.id, date: bookingDate, ...selection },
        paramsSerializer: { indexes: null },
        signal: controller.signal,
      })
      .then(({ data }) => {
        setAvailability(data);
        setAvailabilityState("ready");
        if (bookingDate === initialDate && initialSession) setSelectedSlot(data.available_slots.find(slot => slot.available && slot.batch_schedule_id === initialSession) ?? null);
      })
      .catch((requestError) => {
        if (!axios.isCancel(requestError)) setAvailabilityState("error");
      });
    return () => controller.abort();
  }, [bookingDate, service.id, slug, initialDate, initialSession, selection]);

  const slots = availabilityState === "ready" ? availability?.available_slots ?? [] : [];
  const quote = availabilityState === "ready" ? availability?.appointment_total : null;
  const selectedOptions = Boolean(selection.variant_id || selection.add_on_ids.length || selection.additional_service_ids.length);
  const seatLimit = Math.min(6, selectedSlot?.remaining_capacity ?? 1);
  const bookingSeats = service.booking_mode === "BATCH" && !useDemo ? seats : 1;
  const otherPerson = !privatePlan && (pet || someoneElse);
  const firstGuest = otherPerson ? personName : name;
  const names = Array.from({ length: bookingSeats }, (_, index) => index === 0 ? firstGuest : demo ? "Demo Guest " + (index + 1) : guests[index] ?? "");
  const validPeople = (!otherPerson || personName.trim().length >= 2)
    && (bookingSeats === 1 || (bookingSeats <= seatLimit && names.every(item => item.trim().length >= 2)));
  const advance = useDemo || privatePlan ? 0 : Number(quote?.advance ?? service.advance_token_amount) * bookingSeats;
  const needsAgreement = advance > 0 && (advanceRule === "KEEP" || (refundHours ?? 0) > 0);
  const canSubmit = useMemo(() => {
    if (!validPeople || (needsAgreement && !agreed)) return false;
    if (!bookingDate || !name.trim() || !phone.trim() || availabilityState !== "ready" || (selectedOptions && !quote)) return false;
    if (service.booking_mode === "CUSTOM_ORDER") return Boolean(customStart && customEnd);
    return Boolean(selectedSlot && (!useDemo || selectedSlot.demo_seats_remaining));
  }, [bookingDate, availabilityState, customEnd, customStart, name, phone, selectedSlot, service.booking_mode, selectedOptions, quote, useDemo, needsAgreement, agreed, validPeople]);

  function changeDate(value: string) {
    setBookingDate(value);
    setAvailability(null);
    setAvailabilityState(value ? "loading" : "ready");
    setSelectedSlot(null);
    setStaffId("");
    setSeats(1); setGuests([]); setAgreed(false);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSubmit || submitting || (!verification && !privatePlan)) return;
    setSubmitting(true);
    setError("");
    try {
      const intent: Record<string, unknown> = {
        service_id: service.id,
        turnstile_token: verification,
        customer_name: name,
        ...(otherPerson ? { for_other_name: personName } : {}),
        customer_phone: phone,
        retention_acknowledged: agreed,
        offers_consent: offers,
        customer_note: clinic ? null : note.trim() || null,
        whatsapp_consent: whatsappConsent,
        booking_date: bookingDate,
        custom_field_responses: responses,
      };
      if (service.booking_mode === "APPOINTMENT") {
        if (selectedOptions) {
          intent.appointment = selection;
          intent.expected_appointment = quote;
        }
        intent.start_time = selectedSlot?.start_time;
        if (staffId) intent.staff_member_id = staffId;
      } else if (service.booking_mode === "BATCH") {
        intent.batch_schedule_id = selectedSlot?.batch_schedule_id;
        if (useDemo) intent.use_demo_seat = true;
        if (bookingSeats > 1) {
          intent.seat_count = bookingSeats;
          intent.attendee_names = names;
        }
      } else {
        intent.start_time = customStart;
        intent.end_time = customEnd;
      }
      const planVisit = {
        service_id: service.id, booking_date: bookingDate,
        start_time: intent.start_time, end_time: intent.end_time, staff_member_id: intent.staff_member_id,
        batch_schedule_id: intent.batch_schedule_id, customer_note: intent.customer_note,
        custom_field_responses: responses,
      };
      const choices = JSON.stringify(planVisit);
      if (sent.current.choices !== choices) sent.current = { choices, id: crypto.randomUUID() };
      const { data } = privatePlan ? await axios.post<BookingResult>(apiBaseUrl + "/plans/book", {
        ...planVisit, token: privatePlan.token, request_id: sent.current.id,
      }) : await axios.post<BookingResult>(apiBaseUrl + "/bookings/initiate", intent);
      if (!privatePlan && !demo) try {
        if (remember) localStorage.setItem(`typein:booking:${slug}`, JSON.stringify({ name, phone }));
        else localStorage.removeItem(`typein:booking:${slug}`);
      } catch { /* Local prefill is optional; no credentials or consent stored. */ }
      setResult(data);
    } catch (requestError) {
      if (axios.isAxiosError<ApiError>(requestError)) {
        const code = requestError.response?.data?.error?.code;
        setError(
          code === "SLOT_UNAVAILABLE" || code === "BATCH_FULL"
            ? "That option was just taken. Refresh availability and choose another."
            : requestError.response?.data?.error?.message ?? "We could not confirm this booking.",
        );
      } else {
        setError("We could not confirm this booking.");
      }
    } finally {
      setSubmitting(false);
      setVerification(""); setVerificationAttempt(value => value + 1);
    }
  }

  if (result) {
    const confirmed = result.booking_status === "CONFIRMED";
    const date = whenText(result.booking_date, result.start_time);
    const title = businessVertical === "BEAUTY_CLINIC" || businessVertical === "HEALTH_WELLNESS" ? "a visit" : service.title;
    const message = "Hi " + businessName + ", I booked " + title + " for " + date + ". Name: " + name + ". Booking " + result.booking_reference + ".";
    const managePath = result.management_token ? "/manage/" + encodeURIComponent(result.management_token) : null;
    async function copyBookingLink() {
      if (!managePath) return;
      try {
        await navigator.clipboard.writeText(new URL(managePath, window.location.origin).href);
        setCopyStatus("Link copied. Save it to change your booking later.");
      } catch {
        setCopyStatus("Could not copy the link. Open the booking and copy its address.");
      }
    }
    return (
      <section className="rounded-3xl border border-[var(--brand)]/30 bg-[var(--brand-soft)] p-6 shadow-sm sm:p-8">
        <CheckCircle2 className="text-[var(--brand)]" size={38} aria-hidden="true" />
        <p className="mt-5 text-sm font-semibold uppercase tracking-[0.16em] text-[var(--brand)]">
          {result.booking_status === "PENDING_PAYMENT" ? "Complete your advance payment" : result.booking_status === "PAYMENT_UNDER_REVIEW" ? "" : "Booking confirmed!"}
        </p>
        <h2 className="mt-2 text-3xl font-bold tracking-tight">{result.booking_reference}</h2>
        <p className="mt-6 text-sm font-semibold">{date} to {shortTime(result.end_time)}</p>
        {result.booking_status === "PENDING_PAYMENT" && <p className="mt-6 rounded-2xl bg-white p-4 text-sm leading-6 text-[var(--muted)]">
          Your space is temporarily held.
          {" "}Use the link below to view or manage your booking.
        </p>}
        {result.booking_status === "PAYMENT_UNDER_REVIEW" && <PaymentChecking business={businessName} phone={businessPhone}
          vertical={businessVertical} service={service.title} day={result.booking_date} start={result.start_time}
          name={name} amount={result.amount_to_pay} reference={result.booking_reference} />}
        {result.payment && result.hold_expires_at && <PaymentPanel payment={result.payment} expiresAt={result.hold_expires_at} serverNow={result.server_now} token={result.management_token} business={businessName}
          onClaimed={() => setResult({ ...result, booking_status: "PAYMENT_UNDER_REVIEW", advance_status: "CLAIMED", payment: null, hold_expires_at: null })} />}
        {demo && <DemoPreviews<ManagedBooking> token={result.management_token} version={result.booking_status} onUpdate={showDemoState} />}
        {confirmed && <p className="mt-5 font-semibold">You&apos;re all set. Nothing more to do.</p>}
        {confirmed && businessPhone && <div className="mt-3"><a className="inline-flex min-h-11 items-center rounded-xl border border-[var(--border)] px-4 py-2 text-sm font-semibold"
          href={waLink(businessPhone, message)} target="_blank" rel="noopener noreferrer">
          Message {businessName} on WhatsApp (optional)
        </a></div>}
        {managePath && <Link className="mt-5 inline-block rounded-xl border border-[var(--border)] px-5 py-3 font-bold"
          href={managePath}>View or change this booking</Link>}
        {confirmed && managePath && <>
          <button className="mt-4 block min-h-11 rounded-xl border border-[var(--border)] px-4 py-3 font-semibold"
            onClick={() => void copyBookingLink()}>Copy my booking link</button>
          {copyStatus && <p role="status" className="mt-2">{copyStatus}</p>}
          <a className="mt-4 block font-semibold text-[var(--brand)] underline" href={apiBaseUrl + managePath + "/calendar"} referrerPolicy="no-referrer">Add to calendar (.ics)</a>
        </>}
        {confirmed && <p className="mt-5 text-sm">{demo ? "This is a demo. Nobody will message you." : `Save your booking link. ${businessName} can message you on WhatsApp if anything changes.`}</p>}
      </section>
    );
  }

  return (
    <form id="booking-form" onSubmit={submit} className="min-w-0 scroll-mt-5">
      <fieldset disabled={!hydrated} className="min-w-0 space-y-7">
        {service.booking_mode === "APPOINTMENT" && <AppointmentOptions service={service} otherServices={otherServices}
          selection={selection} quote={quote} onChange={value => {
            setSelection(value); setAvailabilityState("loading"); setSelectedSlot(null); setStaffId(""); setAgreed(false);
          }} />}
        <section className="min-w-0 overflow-hidden rounded-3xl border border-[var(--border)] bg-white p-5 shadow-sm sm:p-7">
          <h2 className="flex items-center gap-2 text-lg font-bold"><CalendarDays size={19} /> Choose a date</h2>
          {!privatePlan && Boolean(service.demo_seats_per_session) && <label className="mt-4 flex gap-2">
            <input type="checkbox" checked={useDemo} onChange={event => {
              setUseDemo(event.target.checked); setSelectedSlot(null); setAgreed(false); setSeats(1); setGuests([]);
            }} /> Book a free trial seat · one per person at this business
          </label>}
          <label className="mt-4 block text-sm font-semibold">Booking date<input type="date" min={minDate} max={maxDate ?? undefined} value={bookingDate} onChange={(event) => changeDate(event.target.value)} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-4 outline-none focus:border-[var(--brand)]" /></label>
          <div className="mt-5">
            {availabilityState === "loading" && <p className="flex items-center gap-2 text-sm text-[var(--muted)]"><LoaderCircle className="animate-spin" size={17} /> Checking live availability…</p>}
            {availabilityState === "error" && <p className="text-sm text-red-700">Availability could not be loaded. Try another date.</p>}
            {bookingDate && availabilityState === "ready" && service.booking_mode !== "CUSTOM_ORDER" &&
              !slots.some(slot => slot.available && (!useDemo || slot.demo_seats_remaining)) &&
              <p className="rounded-xl bg-[#fff7e8] p-4 text-sm text-[#7b5717]">
                {useDemo ? "No free trial seats are available on this date." : "No times left on this date. Please choose another date."}
              </p>}
            {service.booking_mode === "APPOINTMENT" && (
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                {slots.filter((slot) => slot.available).map((slot) => (
                  <button key={slot.start_time} type="button" onClick={() => { setSelectedSlot(slot); setStaffId(slot.available_staff?.some(person => person.id === initialStaff) ? initialStaff ?? "" : ""); }} className={`rounded-xl border px-3 py-3 text-sm font-semibold ${selectedSlot?.start_time === slot.start_time ? "border-[var(--brand)] bg-[var(--brand-soft)] text-[var(--brand)]" : "border-[var(--border)]"}`}>
                    {shortTime(slot.start_time)}
                  </button>
                ))}
              </div>
            )}
            {service.booking_mode === "BATCH" && (
              <div className="space-y-2">
                {slots.filter((slot) => slot.available && (!useDemo || slot.demo_seats_remaining)).map((slot) => (
                  <button key={slot.batch_schedule_id} type="button" onClick={() => { setSelectedSlot(slot); setSeats(1); setGuests([]); setAgreed(false); }} className={`flex w-full items-center justify-between rounded-xl border p-4 text-left ${selectedSlot?.batch_schedule_id === slot.batch_schedule_id ? "border-[var(--brand)] bg-[var(--brand-soft)]" : "border-[var(--border)]"}`}>
                    <span><span className="block font-semibold">{shortTime(slot.start_time)}–{shortTime(slot.end_time)}</span><span className="text-xs text-[var(--muted)]">{slot.remaining_capacity} seats remaining{slot.teacher_name ? ` · ${slot.teacher_name}` : ""}</span></span><Users size={18} />
                  </button>
                ))}
              </div>
            )}
            {service.booking_mode === "CUSTOM_ORDER" && slots.length > 0 && (
              <div className="grid grid-cols-2 gap-3">
                <label className="text-sm font-semibold">From<TimeInput required value={customStart} min={slots[0].start_time} max={slots[0].end_time} onChange={(event) => setCustomStart(event.target.value)} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-3" /></label>
                <label className="text-sm font-semibold">Until<TimeInput required value={customEnd} min={slots[0].start_time} max={slots[0].end_time} onChange={(event) => setCustomEnd(event.target.value)} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-3" /></label>
                <p className="col-span-2 text-xs leading-5 text-[var(--muted)]">Allowed business window: {slots[0].business_open_time}–{slots[0].business_close_time}</p>
              </div>
            )}
          </div>
          {service.booking_mode === "APPOINTMENT" && selectedSlot && (selectedSlot.available_staff?.length ?? 0) > 0 && (
            <label className="mt-5 block text-sm font-semibold">Preferred professional (optional)<select value={staffId} onChange={(event) => setStaffId(event.target.value)} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] bg-white px-3"><option value="">Assign anyone available</option>{selectedSlot.available_staff?.map((member) => <option key={member.id} value={member.id}>{member.name}</option>)}</select></label>
          )}
        </section>

        <section className="min-w-0 overflow-hidden rounded-3xl border border-[var(--border)] bg-white p-5 shadow-sm sm:p-7">
          <h2 className="text-lg font-bold">Your details</h2>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <label className="text-sm font-semibold">Full name<input required readOnly={demo || !!privatePlan} value={name} onChange={(event) => setName(event.target.value)} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-4" /></label>
            <label className="text-sm font-semibold">{businessVertical === "EDUCATION" ? "Parent's or student's mobile number" : "Mobile number"}<input required readOnly={demo || !!privatePlan} type="tel" inputMode="tel" placeholder="9876543210" value={phone} onChange={(event) => setPhone(event.target.value)} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-4" /></label>
          </div>
          {demo && <p className="mt-3 text-sm">This demo uses a made-up name and number. Your own details are not needed.</p>}
          {!privatePlan && !pet && !demo && <fieldset className="mt-4">
            <legend className="font-semibold">Who is this booking for?</legend>
            <div className="mt-2 flex flex-wrap gap-4">
              <label className="flex min-h-11 items-center gap-2"><input type="radio" name="who" checked={!someoneElse} onChange={() => setSomeoneElse(false)}/> Me</label>
              <label className="flex min-h-11 items-center gap-2"><input type="radio" name="who" checked={someoneElse} onChange={() => setSomeoneElse(true)}/> Someone else</label>
            </div>
          </fieldset>}
          {!privatePlan && otherPerson && <label className="mt-3 block">{pet ? "Pet's name" : "Their name"}
            <input className="mt-2 w-full rounded-xl border p-3" required minLength={2} maxLength={160} value={personName} onChange={event => setPersonName(event.target.value)}/>
          </label>}
          {!privatePlan && someoneElse && ["EDUCATION", "YOGA_DANCE"].includes(businessVertical ?? "") &&
            <p className="mt-2 text-sm">If you book for a child, you confirm that you are the parent or have the parent&apos;s permission.</p>}
          {!privatePlan && service.booking_mode === "BATCH" && !useDemo && !service.is_free_demo && selectedSlot && <div className="mt-4 space-y-3">
            <label className="block">How many people?
              <select className="ml-2 rounded-xl border p-2" value={seats} onChange={event => {
                setSeats(Number(event.target.value)); setAgreed(false);
              }}>{Array.from({ length: seatLimit }, (_, index) => <option key={index}>{index + 1}</option>)}</select>
            </label>
            {bookingSeats > 1 && <>
              <label className="block">Person 1<input className="ml-2 rounded-xl border p-2" readOnly value={firstGuest}/></label>
              {names.slice(1).map((guest, index) => <label key={index} className="block">Person {index + 2}
                <input className="ml-2 rounded-xl border p-2" required minLength={2} maxLength={160} readOnly={demo}
                  value={guest} onChange={event => setGuests(values => {
                    const next = [...values]; next[index + 1] = event.target.value; return next;
                  })}/>
              </label>)}
              <p className="text-sm">All {bookingSeats} seats move or cancel together.</p>
            </>}
          </div>}
          {!clinic && !demo && <label className="mt-3 block">Anything we should know? (optional)<textarea className="block w-full rounded-xl border p-3" maxLength={500} value={note} onChange={event => setNote(event.target.value)} /></label>}

          {!privatePlan && !demo && <label className="mt-4 flex items-center gap-3 text-sm"><input type="checkbox" checked={remember} onChange={event => { setRemember(event.target.checked); if (!event.target.checked) { try { localStorage.removeItem(`typein:booking:${slug}`); } catch { /* Optional storage. */ } } }} />Remember my name and phone on this device</label>}
          {privatePlan ? <p className="mt-4 font-semibold">Included in your plan</p> :
            (!selectedOptions || quote) && <p className="mt-4 text-sm font-semibold">{paymentChoice(advance, useDemo ? 0 : Number(quote?.total_price ?? service.price) * bookingSeats)}</p>}
          {advance > 0 && <PaymentTerms business={businessName} amount={advance} rule={advanceRule} hours={refundHours}
            cutoff={cutoff} cancellationAllowed={cancellationAllowed} />}
          {needsAgreement && <label className="mt-4 flex min-h-11 items-center gap-2"><input type="checkbox" required
            checked={agreed} onChange={event => setAgreed(event.target.checked)} /> I understand and agree.</label>}
          {intakeFields.length > 0 && <div className="mt-5 grid gap-4">{intakeFields.map((field) => {
            if (field.field_type === "FILE_UPLOAD") return null;
            if (field.field_type === "BOOLEAN") return <label key={field.id} className="flex items-center gap-3 text-sm font-semibold"><input type="checkbox" checked={Boolean(responses[field.field_label])} onChange={(event) => setResponses({ ...responses, [field.field_label]: event.target.checked })} className="size-5 accent-[var(--brand)]" />{field.field_label}{field.is_required && " *"}</label>;
            if (field.field_type === "DROPDOWN") return <label key={field.id} className="text-sm font-semibold">{field.field_label}{field.is_required && " *"}<select required={field.is_required} value={String(responses[field.field_label] ?? "")} onChange={(event) => setResponses({ ...responses, [field.field_label]: event.target.value })} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] bg-white px-3"><option value="">Choose one</option>{field.options?.map((option) => <option key={option}>{option}</option>)}</select></label>;
            return <label key={field.id} className="text-sm font-semibold">{field.field_label}{field.is_required && " *"}<input required={field.is_required} value={String(responses[field.field_label] ?? "")} onChange={(event) => setResponses({ ...responses, [field.field_label]: event.target.value })} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-4" /></label>;
          })}</div>}
        </section>

        {error && <p role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</p>}
        {!privatePlan && <BookingVerification key={verificationAttempt} onToken={setVerification} />}
        {!privatePlan && !demo && <><label className="flex min-h-11 items-center gap-2 text-sm"><input type="checkbox"
          checked={offers} onChange={event => setOffers(event.target.checked)} />
          {businessName} can also send me reminders and offers on WhatsApp (optional)</label>
        <p className="text-sm leading-6">By confirming, you agree that {businessName} can message you on WhatsApp about this booking. You can stop this any time from your booking page.</p></>}
        <button type="submit" disabled={!canSubmit || submitting || (!privatePlan && !verification)} className="flex h-14 w-full items-center justify-center gap-2 rounded-2xl bg-[var(--brand)] font-bold text-white shadow-lg transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50">
          {submitting ? <><LoaderCircle className="animate-spin" size={19} /> Confirming booking…</> : <><Clock3 size={19} /> {advance > 0 ? "Hold my time and pay" : "Confirm booking"}</>}
        </button>
      </fieldset>
    </form>
  );
}
