"use client";

import axios from "axios";
import Image from "next/image";
import { useEffect, useState } from "react";

import { apiBaseUrl, rupees } from "@/lib/api";
import type { PaymentInstructions } from "@/lib/types";

export function PaymentPanel({ payment, expiresAt, serverNow, token, onClaimed }: {
  payment: PaymentInstructions; expiresAt: string; serverNow: string; token: string;
  onClaimed: () => void;
}) {
  const [elapsed, setElapsed] = useState(0);
  const [busy, setBusy] = useState(false);
  const [reference, setReference] = useState("");
  const [message, setMessage] = useState("");
  const [expiredByServer, setExpired] = useState(false);
  useEffect(() => {
    const started = performance.now();
    const timer = window.setInterval(() => setElapsed(performance.now() - started), 1000);
    return () => window.clearInterval(timer);
  }, [expiresAt, serverNow]);
  const remaining = Math.max(0, Math.ceil((Date.parse(expiresAt) - Date.parse(serverNow) - elapsed) / 1000));
  const expired = expiredByServer || remaining === 0;
  async function copy() {
    try { await navigator.clipboard.writeText(payment.upi_id); setMessage("UPI ID copied."); }
    catch { setMessage("Copy is unavailable. Select and copy the UPI ID below."); }
  }
  async function claim() {
    if (busy || expired) return;
    setBusy(true); setMessage("");
    try {
      await axios.post(`${apiBaseUrl}/manage/${encodeURIComponent(token)}/payment-claim`, {
        transaction_reference: reference.trim() || null,
      });
      onClaimed();
    } catch (error) {
      if (axios.isAxiosError(error)) {
        if (error.response?.data?.error?.code === "HOLD_EXPIRED") setExpired(true);
        setMessage(error.response?.data?.error?.message ?? "Could not record your claim. Refresh to check before retrying.");
      } else setMessage("Could not record your claim. Refresh to check before retrying.");
    } finally { setBusy(false); }
  }
  return <section className="mt-5 rounded-2xl border border-[var(--border)] bg-white p-5">
    <h2 className="text-xl font-bold">{expired ? "This hold has expired" : `Advance ${rupees(payment.amount)}`}</h2>
    {expired ? <p className="mt-3">Do not pay using these instructions. Contact the business if you already paid; this booking is not confirmed.</p> : <>
      <p className="mt-3">Pay directly to {payment.payee_name}. The space is held for {Math.floor(remaining / 60)}:{String(remaining % 60).padStart(2, "0")}.</p>
      <Image src={payment.qr_image} alt={`UPI QR for ${payment.payee_name}, ${rupees(payment.amount)}`} width={240} height={240} unoptimized className="mt-4 max-w-full" />
      <a className="mt-3 mr-3 inline-block rounded-xl border p-3" href={payment.qr_image} download="upi-advance.png">Download QR</a>
      <a className="mt-3 inline-block rounded-xl bg-[var(--brand)] px-4 py-3 font-bold text-white" href={payment.upi_uri}>Pay with UPI app</a>
      <label className="mt-4 block text-sm">UPI ID<input readOnly value={payment.upi_id} onFocus={(event) => event.target.select()} className="mt-2 w-full rounded-xl border p-3" /></label>
      <button type="button" onClick={() => void copy()} className="mt-2 rounded-xl border px-4 py-2">Copy UPI ID</button>
      <p className="mt-3 break-words text-sm">Payment reference: {payment.reference}</p>
      <p className="mt-2 text-sm">If your app rejects the link, copy the UPI ID and enter the amount and reference yourself.</p>
      <label className="mt-4 block rounded-xl bg-amber-50 p-3 font-semibold">UTR / Transaction reference (optional)<input value={reference} maxLength={120} onChange={(event) => setReference(event.target.value)} className="mt-2 w-full rounded-xl border p-3" /></label>
      <p className="mt-3 text-sm">“I’ve paid” records your claim. The owner must verify receipt; typein does not collect or refund this money.</p>
      <button type="button" disabled={busy} onClick={() => void claim()} className="mt-4 rounded-xl bg-[var(--brand)] px-5 py-3 font-bold text-white disabled:opacity-50">{busy ? "Recording…" : "I’ve paid"}</button>
    </>}
    {message && <p role="status" className="mt-3 text-sm">{message}</p>}
  </section>;
}
