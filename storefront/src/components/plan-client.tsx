"use client";
import axios from "axios";
import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { BookingVerification } from "@/components/booking-verification";
import { DemoPreviews } from "@/components/demo-previews";
import { PaymentPanel } from "@/components/payment-panel";
import { apiBaseUrl, rupees } from "@/lib/api";
import { DEMO_CUSTOMER } from "@/lib/demo";
import type { PlanOffer, PlanPayment, PrivatePlan } from "@/lib/plans";
import { displayDate, displayTime, planStatus } from "@/lib/time";

type PlanResult = PlanPayment & { token: string };
type Batch = {
  id: string; name: string; day: string; weekday: number; start_time: string;
  group: string; group_time: string; left: number;
};
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const requestError = (error: unknown) => axios.isAxiosError(error)
  ? error.response?.data?.error?.message ?? "Please try again shortly." : "Please try again shortly.";

export function JoinPlanForm({ demo = false, slug, business, offer, today, latest, pet, gym }: {
  demo?: boolean; slug: string; business: string; offer: PlanOffer; today: string; latest: string; pet: boolean; gym: boolean;
}) {
  const [verification, setVerification] = useState("");
  const [challenge, setChallenge] = useState(0);
  const [someone, setSomeone] = useState(false);
  const [start, setStart] = useState(today);
  const [classOptions, setClassOptions] = useState<{date: string; days: Batch[] }>();
  const [selected, setSelected] = useState<string[]>([]);
  const batches = classOptions?.date === start ? classOptions.days : [];
  const groups = new Map<string, Batch[]>();
  for (const day of batches) {
    const days = groups.get(day.group) ?? [];
    days.push(day);
    groups.set(day.group, days);
  }
  const loadingClasses = offer.kind === "MONTHLY" && classOptions?.date !== start;
  const needsClass = !gym && batches.some(day => day.left > 0);
  const [result, setResult] = useState<PlanResult>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const onToken = useCallback((value: string) => setVerification(value), []);
  const showDemoState = useCallback((data: PrivatePlan) => setResult(current => current && {
    ...current, status: data.status === "ACTIVE" && !data.due ? "ACTIVE" : current.status,
  }), []);
  const path = apiBaseUrl + "/storefront/" + encodeURIComponent(slug) + "/plans/" + offer.id;
  useEffect(() => {
    if (!start || offer.kind !== "MONTHLY") return;
    const controller = new AbortController();
    void axios.get<Batch[]>(path + "/classes", { params: { starts_on: start }, signal: controller.signal })
      .then(({ data }) => setClassOptions({date: start, days: data}))
      .catch(error => { if (!axios.isCancel(error)) setError(requestError(error)); });
    return () => controller.abort();
  }, [path, start, offer.kind]);
  async function join(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (busy || !verification || loadingClasses) return;
    if (needsClass && !selected.length) { setError("Choose at least one class."); return; }
    const values = new FormData(event.currentTarget);
    setBusy(true); setError("");
    try {
      const { data } = await axios.post<PlanResult>(path, {
        customer_name: values.get("name"), customer_phone: values.get("phone"),
        for_other_name: pet || someone ? values.get("person") : null, starts_on: start,
        batch_ids: selected, offers_consent: values.has("reminders"),
        whatsapp_consent: true, turnstile_token: verification,
      });
      setResult(data);
    } catch (error) { setError(requestError(error)); }
    finally { setBusy(false); setVerification(""); setChallenge(value => value + 1); }
  }
  if (result) return <>
    {result.payment && result.expires_at ? <PaymentPanel payment={result.payment} expiresAt={result.expires_at}
      serverNow={result.server_now} token={result.token} business={business} plan
      onClaimed={() => setResult({ ...result, status: "CLAIMED", payment: null })}/> :
      <p role="status" className="my-4">{result.status === "ACTIVE" ? "The plan is active." : result.status === "CLAIMED" ? business + " will check your payment. Your seat stays held."
        : "Request sent. " + business + " will contact you about the payment."}</p>}
    {demo && <DemoPreviews<PrivatePlan> plan token={result.token} version={result.status} onUpdate={showDemoState}/>}
    <Link href={"/plan/" + result.token} className="mt-4 inline-flex min-h-11 items-center underline" referrerPolicy="no-referrer">Save your private plan page</Link></>;
  const field = "w-full rounded-xl border border-[var(--border)] p-3";
  return <form onSubmit={event => void join(event)} className="mt-4 grid gap-4 rounded-2xl border p-4">
    <label>Full name<input className={field} name="name" readOnly={demo} defaultValue={demo ? DEMO_CUSTOMER.name : undefined} required minLength={2} maxLength={160}/></label>
    <label>Mobile number<input className={field} name="phone" readOnly={demo} defaultValue={demo ? DEMO_CUSTOMER.phone : undefined} type="tel" inputMode="tel" required/></label>
    {demo && <p className="text-sm">This demo uses a made-up name and number. Your own details are not needed.</p>}
    {!pet && !demo && <fieldset><legend>Who is this plan for?</legend>
      <label className="mr-4"><input type="radio" name="who" checked={!someone} onChange={() => setSomeone(false)}/> Me</label>
      <label><input type="radio" name="who" checked={someone} onChange={() => setSomeone(true)}/> Someone else</label></fieldset>}
    {(pet || someone) && <label>{pet ? "Pet’s name" : "Their name"}<input className={field} name="person" required minLength={2} maxLength={160}/></label>}
    <label>Start date<input className={field} type="date" required min={today} max={latest} value={start} onChange={event => { setSelected([]); setStart(event.target.value); }}/></label>
    {batches.length > 0 && <fieldset className="grid gap-3"><legend>Choose your classes</legend>
      {[...groups].map(([key, days]) => {
        const available = days.filter(day => day.left > 0);
        const ids = available.map(day => day.id);
        const chosen = days.some(day => selected.includes(day.id));
        const left = Math.min(...days.map(day => day.left));
        return <div key={key} className="rounded-xl border p-2">
          <label className="flex min-h-11 items-center gap-2"><input type="checkbox"
            checked={chosen} disabled={!available.length} onChange={() => {
              setError("");
              setSelected(previous => chosen ? previous.filter(id => !ids.includes(id)) : [...previous, ...ids]);
            }}/>
            <span>{days[0].name} · {days.map(day => WEEKDAYS[day.weekday]).join(", ")} · {displayTime(days[0].group_time)}
              {" · " + left + (left === 1 ? " seat left" : " seats left")}</span></label>
          {chosen && <div className="pl-5">{days.map(day => <label key={day.id} className="flex min-h-11 items-center gap-2">
            <input type="checkbox" checked={selected.includes(day.id)} disabled={!day.left}
              onChange={() => { setError(""); setSelected(previous => previous.includes(day.id)
                ? previous.filter(id => id !== day.id) : [...previous, day.id]); }}/>
            {WEEKDAYS[day.weekday]} · {displayTime(day.start_time)}{day.left ? "" : " · Full"}</label>)}</div>}
        </div>;
      })}
    </fieldset>}
    {!demo && <><p>By confirming, you agree that {business} can message you on WhatsApp about your plan.</p>
    <label><input type="checkbox" name="reminders"/> {business} can also send me reminders and offers on WhatsApp (optional)</label></>}
    <BookingVerification key={challenge} onToken={onToken}/>
    {error && <p role="alert" className="text-red-700">{error}</p>}
    <button className="min-h-11 rounded-xl bg-[var(--brand)] px-4 font-bold text-white disabled:opacity-50" disabled={!verification || busy || loadingClasses}>
      {busy ? "Saving…" : "Join"}</button>
  </form>;
}

export function PrivatePlanPanel({ initial: first, token, businessDay }: {
  initial: PrivatePlan; token: string; businessDay: string;
}) {
  const [initial, setPlan] = useState(first);
  const demo = !!first.demo_previews;
  const [pay, setPay] = useState<PlanPayment>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [reported, setReported] = useState(initial.due?.status === "CLAIMED");
  const { name, business_name: business, person } = initial;
  const showDemoState = useCallback((data: PrivatePlan) => {
    setPlan(data);
    if (!data.due) setPay(current => current?.status === "CLAIMED" ? undefined : current);
  }, []);
  async function startPayment() {
    setBusy(true); setError("");
    try { const { data } = await axios.post<PlanPayment>(apiBaseUrl + "/plans/" + encodeURIComponent(token) + "/renew"); setPay(data); }
    catch (error) { setError(requestError(error)); } finally { setBusy(false); }
  }
  async function reportPayment() {
    setBusy(true); setError("");
    try {
      await axios.post(apiBaseUrl + "/plans/" + encodeURIComponent(token) + "/payment-claim", {});
      setReported(true);
    } catch (error) { setError(requestError(error)); } finally { setBusy(false); }
  }
  return <div className="space-y-4">
    <h1 className="text-3xl font-bold">{name}</h1><p>{business} · {person}</p>
    <p>{planStatus(initial.status)} · {initial.kind === "MONTHLY" ? initial.paid_till
      ? "Paid till " + displayDate(initial.paid_till, businessDay) : "Fee not yet recorded" : initial.sessions_left + " sessions left"}</p>
    {initial.status === "DECLINED" && (reported ? <p role="status">{business} will check your payment.</p> :
      <section className="rounded-2xl border p-4"><p>{business} did not accept this plan request. Please do not pay now.</p>
        <button type="button" className="mt-3 min-h-11 rounded-xl border px-4 py-3 font-bold" disabled={busy}
          onClick={() => void reportPayment()}>I have already paid</button></section>)}
    {["ACTIVE", "REQUESTED"].includes(initial.status) && !pay && <button className="rounded-xl bg-[var(--brand)] px-4 py-3 font-bold text-white"
      disabled={busy} onClick={() => void startPayment()}>{initial.kind === "MONTHLY" ? "Pay " + rupees(initial.price) : "Renew"}</button>}
    {pay?.payment && pay.expires_at && <PaymentPanel payment={pay.payment} expiresAt={pay.expires_at} serverNow={pay.server_now}
      token={token} business={business} plan renewal onClaimed={() => setPay({ ...pay, status: "CLAIMED", payment: null })}/>}
    {pay?.status === "CLAIMED" && <p role="status">{business} will check your payment.</p>}
    {demo && <DemoPreviews<PrivatePlan> plan token={token} version={pay?.status ?? ""} initial={first.demo_previews} onUpdate={showDemoState}/>}
    {error && <p role="alert">{error}</p>}
    {initial.status === "ACTIVE" && <section><h2 className="text-lg font-bold">Book with my plan</h2>
      {initial.services.map(service => <Link className="my-2 block min-h-11 rounded-xl border p-3" referrerPolicy="no-referrer"
        href={"/plan/" + token + "/book/" + service.id} key={service.id}>{service.title}</Link>)}</section>}
    {([{label: "Upcoming", visits: initial.upcoming}, {label: "History", visits: initial.history}]).map(({label, visits}) =>
      <section key={label}><h2 className="text-lg font-bold">{label}</h2>{visits.length ? <ul>{visits.map((visit, index) =>
        <li key={index}>{displayDate(visit.date, businessDay, true)}, {displayTime(visit.start_time)} · {visit.service} · {["COMPLETED", "CAME"].includes(visit.status) ? "Came" : ["NO_SHOW", "DID_NOT_COME"].includes(visit.status) ? "Didn’t come" : "Booked"}</li>)}</ul> : <p>No visits yet.</p>}</section>)}
  </div>;
}
