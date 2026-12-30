"use client";

import axios from "axios";
import { useEffect, useState } from "react";

import { apiBaseUrl } from "@/lib/api";
import type { DemoPreviews as Previews, ManagedBooking } from "@/lib/types";
import type { PrivatePlan } from "@/lib/plans";

const EVERY = 1500;

/** Two pictures of what a real store does. Nothing here sends a message. */
export function DemoPreviews<T extends ManagedBooking | PrivatePlan>({ token, plan = false, version, initial, onUpdate }: {
  token: string; plan?: boolean; version: string; initial?: Previews | null; onUpdate: (data: T) => void;
}) {
  const [previews, setPreviews] = useState<Previews | null>(initial ?? null);
  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const controller = new AbortController();
    async function load(left: number) {
      let waiting = true;
      try {
        const { data } = await axios.get<T>(
          `${apiBaseUrl}/${plan ? "plans" : "manage"}/${encodeURIComponent(token)}`, { signal: controller.signal });
        if (stopped) return;
        setPreviews(data.demo_previews ?? null);
        onUpdate(data);
        waiting = "booking_status" in data ? data.booking_status === "PAYMENT_UNDER_REVIEW" : data.due?.status === "CLAIMED";
      } catch { if (stopped) return; }
      if (waiting && left > 0) timer = setTimeout(() => void load(left - 1), EVERY);
    }
    void load(20);
    return () => { stopped = true; controller.abort(); clearTimeout(timer); };
  }, [token, plan, version, onUpdate]);
  if (!previews) return null;
  const { message, owner } = previews;
  return <section aria-label="Demo previews" className="mt-6 grid gap-4 text-left sm:grid-cols-2">
    <figure className="min-w-0 rounded-2xl border border-[var(--border)] bg-white p-4">
      <figcaption className="text-sm font-bold">The WhatsApp message you can send with one tap
        <span className="ml-2 rounded-full bg-[#fff1d7] px-2 py-0.5 text-xs font-semibold text-[#80570f]">Preview</span></figcaption>
      <div className="mt-3 rounded-xl bg-[#e9e2d8] p-3">
        {message ? <p className="ml-4 whitespace-pre-line rounded-xl rounded-tr-none bg-[#dcf8c6] p-3 text-sm text-[#18231d] [overflow-wrap:anywhere]">{message}</p>
          : <p className="p-2 text-sm">The message is ready here when the payment is received.</p>}
      </div>
    </figure>
    <figure className="min-w-0 rounded-2xl border border-[var(--border)] bg-white p-4">
      <figcaption className="text-sm font-bold">What you see in typein
        <span className="ml-2 rounded-full bg-[#fff1d7] px-2 py-0.5 text-xs font-semibold text-[#80570f]">Preview</span></figcaption>
      <div className="mt-3 rounded-xl border border-[var(--border)] p-3 text-sm [overflow-wrap:anywhere]">
        <p className="text-[#637069]">{owner.when}</p>
        <p className="mt-1 text-base font-bold">{owner.customer}</p>
        <p>{owner.title}</p>
        <p className="mt-3 flex flex-wrap items-center gap-2">
          <span role="status" className="rounded-full bg-[var(--brand-soft)] px-3 py-1 font-semibold text-[var(--brand)]">{owner.status}</span>
          <span>{owner.money}</span></p>
        {owner.status === "Payment to check" && <p className="mt-2 text-[#637069]">In a real store you check your UPI app and tap Received. This demo does it for you in a few seconds.</p>}
      </div>
    </figure>
  </section>;
}
