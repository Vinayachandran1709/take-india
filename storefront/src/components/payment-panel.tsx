"use client";

import axios from "axios";
import Image from "next/image";
import { useEffect, useRef, useState } from "react";

import { apiBaseUrl, rupees } from "@/lib/api";
import type { PaymentInstructions } from "@/lib/types";
import { useHydrated } from "@/lib/use-hydrated";

export function PaymentPanel({ payment, expiresAt, serverNow, token, business, onClaimed, plan = false, renewal = false }: {
  payment: PaymentInstructions; expiresAt: string; serverNow: string; token: string; business: string;
  onClaimed: () => void;
  plan?: boolean;
  renewal?: boolean;
}) {
  const hydrated = useHydrated();
  const [elapsed, setElapsed] = useState(0);
  const [busy, setBusy] = useState(false);
  const [reference, setReference] = useState("");
  const [message, setMessage] = useState("");
  const [opened, setOpened] = useState(false);
  const upi = useRef<HTMLInputElement>(null);
  const amountInput = useRef<HTMLInputElement>(null);
  const numeric = Number(payment.amount);
  const amount = Number.isInteger(numeric) ? String(numeric) : numeric.toFixed(2);
  const [expiredByServer, setExpired] = useState(false);
  useEffect(() => {
    const started = performance.now();
    const timer = window.setInterval(() => setElapsed(performance.now() - started), 1000);
    return () => window.clearInterval(timer);
  }, [expiresAt, serverNow]);
  const remaining = Math.max(0, Math.ceil((Date.parse(expiresAt) - Date.parse(serverNow) - elapsed) / 1000));
  const expired = expiredByServer || remaining === 0;
  async function copy(value: string, label: string, input: HTMLInputElement | null) {
    try { await navigator.clipboard.writeText(value); setMessage(label + " copied."); }
    catch { input?.focus(); input?.select(); setMessage("Press and hold to copy."); }
  }
  async function claim() {
    if (busy || expired) return;
    setBusy(true); setMessage("");
    try {
      await axios.post(`${apiBaseUrl}/${plan ? "plans" : "manage"}/${encodeURIComponent(token)}/payment-claim`, {
        transaction_reference: reference.trim() || null,
      });
      onClaimed();
    } catch (error) {
      if (axios.isAxiosError(error)) {
        if (error.response?.data?.error?.code === "HOLD_EXPIRED") setExpired(true);
        setMessage(error.response?.data?.error?.message ?? "We could not save this. Refresh the page before you try again.");
      } else setMessage("We could not save this. Refresh the page before you try again.");
    } finally { setBusy(false); }
  }
  if (payment.mode === "DEMO") return <section className="mt-5 rounded-2xl border border-[var(--border)] bg-white p-5">
    <h2 className="text-xl font-bold">{expired ? "This hold has expired" : "Pay " + rupees(payment.amount) + " to confirm"}</h2>
    {!expired && <>
      <p className="mt-3">In a real store your customer pays your UPI ID here. This is a demo, do not pay.</p>
      <button type="button" disabled={!hydrated || busy} onClick={() => void claim()} className="mt-4 min-h-11 rounded-xl bg-[var(--brand)] px-5 py-3 font-bold text-white disabled:opacity-50">{busy ? "Recording…" : "I've paid (demo)"}</button>
    </>}
    {message && <p role="status" className="mt-3 text-sm">{message}</p>}
  </section>;
  return <section className="mt-5 rounded-2xl border border-[var(--border)] bg-white p-5">
    <h2 className="text-xl font-bold">{expired ? "This hold has expired" : "Pay " + rupees(payment.amount) + " to confirm"}</h2>
    {expired ? <p className="mt-3">Do not pay using these instructions. Contact the business if you already paid; this booking is not confirmed.</p> : <>
      <p className="mt-3">Pay directly to {payment.payee_name}. {renewal ? "These payment instructions expire in" : plan ? "Your seat is held for" : "Your time is held for"} {String(Math.floor(remaining / 60)).padStart(2, "0")}:{String(remaining % 60).padStart(2, "0")}.</p>
      <label className="mt-4 block text-sm">UPI ID<input ref={upi} readOnly value={payment.upi_id} className="mt-2 w-full rounded-xl border p-3" /></label>
      <button type="button" disabled={!hydrated} onClick={() => void copy(payment.upi_id, "UPI ID", upi.current)} className="mt-2 min-h-11 rounded-xl bg-[var(--brand)] px-4 py-2 font-bold text-white">Copy UPI ID</button>
      <label className="mt-4 block text-sm">Amount<input ref={amountInput} readOnly value={amount} className="mt-2 w-full rounded-xl border p-3" /></label>
      <button type="button" disabled={!hydrated} onClick={() => void copy(amount, "Amount", amountInput.current)} className="mt-2 min-h-11 rounded-xl border px-4 py-2">Copy amount</button>
      {payment.upi_uri && <a className="mt-3 block min-h-11 w-fit rounded-xl border px-4 py-3" href={hydrated ? payment.upi_uri : undefined} aria-disabled={!hydrated} onClick={() => setOpened(true)}>Pay with UPI app</a>}
      {opened && <p className="mt-3 text-sm">Nothing opened, or the payment failed? Copy the UPI ID and pay in your UPI app.</p>}
      <ol className="mt-4 list-inside list-decimal space-y-1 text-sm">
        <li>Copy the UPI ID.</li><li>Open GPay, PhonePe, Paytm or any UPI app and pay {rupees(payment.amount)}.</li>
        <li>Come back here and tap I&apos;ve paid.</li>
      </ol>
      <details className="mt-4 rounded-xl border p-3">
        <summary className="min-h-11 cursor-pointer py-2">Paying from another phone? Scan the QR</summary>
        <Image src={payment.qr_image} alt={payment.payee_name + " payment QR"} width={240} height={240} unoptimized className="mt-4 max-w-full" />
        {numeric <= 2000 && <a className="mt-3 inline-block min-h-11 rounded-xl border p-3" href={payment.qr_image} download="upi-payment.png">Save QR</a>}
      </details>
      <label className="mt-4 block text-sm font-semibold">UPI Ref No or UTR (optional)<input value={reference} disabled={!hydrated} maxLength={60} onChange={(event) => setReference(event.target.value)} className="mt-2 w-full rounded-xl border p-3" /></label>
      <p className="mt-2 text-sm">It is the 12-digit number shown after you pay.</p>
      <button type="button" disabled={!hydrated || busy} onClick={() => void claim()} className="mt-4 min-h-11 rounded-xl bg-[var(--brand)] px-5 py-3 font-bold text-white disabled:opacity-50">{busy ? "Recording…" : "I've paid"}</button>
      <p className="mt-3 text-sm">{business} checks the payment and then confirms your {plan ? "plan" : "booking"}. typein does not collect or return this money.</p>
    </>}
    {message && <p role="status" className="mt-3 text-sm">{message}</p>}
  </section>;
}
