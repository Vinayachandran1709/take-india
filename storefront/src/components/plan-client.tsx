"use client";
import axios from "axios";
import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { BookingVerification } from "@/components/booking-verification";
import { PaymentPanel } from "@/components/payment-panel";
import { apiBaseUrl, rupees } from "@/lib/api";
import type { PlanOffer, PlanPayment, PrivatePlan } from "@/lib/plans";
import { whenText } from "@/lib/whatsapp";
import { displayDate, planStatus } from "@/lib/time";

type PlanResult = PlanPayment & { token: string };
type Batch = { id: string; name: string; day: string; start_time: string; left: number };
const requestError = (error: unknown) => axios.isAxiosError(error)
  ? error.response?.data?.error?.message ?? "Please try again shortly." : "Please try again shortly.";

export function JoinPlanForm({ slug, business, offer, today, latest, pet }: {
  slug: string; business: string; offer: PlanOffer; today: string; latest: string; pet: boolean;
}) {
  const [verification, setVerification] = useState("");
  const [challenge, setChallenge] = useState(0);
  const [someone, setSomeone] = useState(false);
  const [start, setStart] = useState(today);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [result, setResult] = useState<PlanResult>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const onToken = useCallback((value: string) => setVerification(value), []);
  const path = apiBaseUrl + "/storefront/" + encodeURIComponent(slug) + "/plans/" + offer.id;
  useEffect(() => {
    if (!start || offer.kind !== "MONTHLY") return;
    const controller = new AbortController();
    void axios.get<Batch[]>(path + "/classes", { params: { starts_on: start }, signal: controller.signal })
      .then(({ data }) => setBatches(data)).catch(error => { if (!axios.isCancel(error)) setError(requestError(error)); });
    return () => controller.abort();
  }, [path, start, offer.kind]);
  async function join(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (busy || !verification) return;
    const values = new FormData(event.currentTarget);
    setBusy(true); setError("");
    try {
      const { data } = await axios.post<PlanResult>(path, {
        customer_name: values.get("name"), customer_phone: values.get("phone"),
        for_other_name: pet || someone ? values.get("person") : null, starts_on: start,
        batch_ids: values.getAll("batches"), offers_consent: values.has("reminders"),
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
      <p role="status" className="my-4">{result.status === "CLAIMED" ? business + " will check your payment. Your seat stays held."
        : "Request sent. " + business + " will contact you about the payment."}</p>}
    <Link href={"/plan/" + result.token} className="underline" referrerPolicy="no-referrer">Save your private plan page</Link></>;
  const field = "w-full rounded-xl border border-[var(--border)] p-3";
  return <form onSubmit={event => void join(event)} className="mt-4 grid gap-4 rounded-2xl border p-4">
    <label>Full name<input className={field} name="name" required minLength={2} maxLength={160}/></label>
    <label>Mobile number<input className={field} name="phone" type="tel" inputMode="tel" required/></label>
    {!pet && <fieldset><legend>Who is this plan for?</legend>
      <label className="mr-4"><input type="radio" name="who" checked={!someone} onChange={() => setSomeone(false)}/> Me</label>
      <label><input type="radio" name="who" checked={someone} onChange={() => setSomeone(true)}/> Someone else</label></fieldset>}
    {(pet || someone) && <label>{pet ? "Pet’s name" : "Their name"}<input className={field} name="person" required minLength={2} maxLength={160}/></label>}
    <label>Start date<input className={field} type="date" required min={today} max={latest} value={start} onChange={event => setStart(event.target.value)}/></label>
    {batches.length > 0 && <fieldset key={start} className="grid gap-2"><legend>Choose classes with seats left</legend>
      {batches.map(item => <label key={item.id}><input type="checkbox" name="batches" value={item.id} disabled={item.left < 1}/>
        {" " + item.name + " · " + whenText(item.day, item.start_time) + " · " + item.left + " seats left"}</label>)}</fieldset>}
    <p>By confirming, you agree that {business} can message you on WhatsApp about your plan.</p>
    <label><input type="checkbox" name="reminders"/> {business} can also send me reminders and offers on WhatsApp (optional)</label>
    <BookingVerification key={challenge} onToken={onToken}/>
    {error && <p role="alert" className="text-red-700">{error}</p>}
    <button className="min-h-11 rounded-xl bg-[var(--brand)] px-4 font-bold text-white disabled:opacity-50" disabled={!verification || busy}>
      {busy ? "Saving…" : "Join"}</button>
  </form>;
}

export function PrivatePlanPanel({ initial, token }: { initial: PrivatePlan; token: string }) {
  const [pay, setPay] = useState<PlanPayment>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { name, business_name: business, person } = initial;
  async function startPayment() {
    setBusy(true); setError("");
    try { const { data } = await axios.post<PlanPayment>(apiBaseUrl + "/plans/" + encodeURIComponent(token) + "/renew"); setPay(data); }
    catch (error) { setError(requestError(error)); } finally { setBusy(false); }
  }
  return <div className="space-y-4">
    <h1 className="text-3xl font-bold">{name}</h1><p>{business} · {person}</p>
    <p>{planStatus(initial.status)} · {initial.kind === "MONTHLY" ? initial.paid_till
      ? "Paid till " + displayDate(initial.paid_till) : "Fee not yet recorded" : initial.sessions_left + " sessions left"}</p>
    {["ACTIVE", "REQUESTED"].includes(initial.status) && !pay && <button className="rounded-xl bg-[var(--brand)] px-4 py-3 font-bold text-white"
      disabled={busy} onClick={() => void startPayment()}>{initial.kind === "MONTHLY" ? "Pay " + rupees(initial.price) : "Renew"}</button>}
    {pay?.payment && pay.expires_at && <PaymentPanel payment={pay.payment} expiresAt={pay.expires_at} serverNow={pay.server_now}
      token={token} business={business} plan renewal onClaimed={() => setPay({ ...pay, status: "CLAIMED", payment: null })}/>}
    {pay?.status === "CLAIMED" && <p role="status">{business} will check your payment.</p>}
    {error && <p role="alert">{error}</p>}
    {initial.status === "ACTIVE" && <section><h2 className="text-lg font-bold">Book with my plan</h2>
      {initial.services.map(service => <Link className="my-2 block min-h-11 rounded-xl border p-3" referrerPolicy="no-referrer"
        href={"/plan/" + token + "/book/" + service.id} key={service.id}>{service.title}</Link>)}</section>}
    {([{label: "Upcoming", visits: initial.upcoming}, {label: "History", visits: initial.history}]).map(({label, visits}) =>
      <section key={label}><h2 className="text-lg font-bold">{label}</h2>{visits.length ? <ul>{visits.map((visit, index) =>
        <li key={index}>{whenText(visit.date, visit.start_time)} · {visit.service} · {["COMPLETED", "CAME"].includes(visit.status) ? "Came" : ["NO_SHOW", "DID_NOT_COME"].includes(visit.status) ? "Didn’t come" : "Booked"}</li>)}</ul> : <p>No visits yet.</p>}</section>)}
  </div>;
}
