"use client";
import { displayTime } from '@/lib/time';
import { useHydrated } from '@/lib/use-hydrated';


import axios from "axios";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiBaseUrl } from "@/lib/api";
import type { AvailabilitySlot, Service } from "@/lib/types";

export function ClassTimetable({ slug, services, today, lastDate, timezone }: { slug: string; services: Service[]; today: string; lastDate?: string | null; timezone: string }) {
  const hydrated = useHydrated();
  const [date, setDate] = useState(today);
  const [service, setService] = useState("");
  const [teacher, setTeacher] = useState("");
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [rows, setRows] = useState<{ service: Service; slot: AvailabilitySlot }[]>([]);
  useEffect(() => {
    if (!date) return;
    const controller = new AbortController();
    if (!services.some(item => item.booking_mode === "BATCH")) return;
    void axios.get<Record<string, AvailabilitySlot[]>>(`${apiBaseUrl}/storefront/${encodeURIComponent(slug)}/opening-times`, {
      params: { date }, signal: controller.signal,
    }).then(({data}) => {
      if (controller.signal.aborted) return;
      const items = services.flatMap(item => (data[item.id] ?? []).map(slot => ({service:item, slot})));
      setRows(items.sort((a,b) => a.slot.start_time.localeCompare(b.slot.start_time)));
      setState("ready");
    })
      .catch(() => { if (!controller.signal.aborted) setState("error"); });
    return () => controller.abort();
  }, [date, services, slug]);
  const classes = services.filter(item => item.booking_mode === "BATCH");
  if (!classes.length) return null;
  const teachers = [...new Set(rows.map(item => item.slot.teacher_name).filter((item): item is string => Boolean(item)))].sort();
  const visible = rows.filter(item => (!service || item.service.id === service) && (!teacher || item.slot.teacher_name === teacher));
  return <section className="mt-10 rounded-3xl border border-[var(--border)] bg-white p-5 sm:p-7"><h2 className="text-xl font-bold">Class timetable</h2><p className="mt-2 text-sm text-[var(--muted)]">Live times and seats in {timezone}.</p>
    <div className="mt-4 grid grid-cols-4 gap-2 sm:grid-cols-7" role="group" aria-label="Class date">
      {Array.from({length:7},(_,offset) => {
        const value = new Date(today + "T12:00:00Z");
        value.setUTCDate(value.getUTCDate() + offset);
        const key = value.toISOString().slice(0,10);
        return <button type="button" key={key} className="min-h-11 rounded-lg border px-1 aria-pressed:bg-[var(--brand-soft)]"
          disabled={!hydrated || Boolean(lastDate && key>lastDate)} aria-pressed={key===date}
          onClick={() => {if (key!==date) {setDate(key);setRows([]);setState("loading");setTeacher("");}}}>
          {offset===0 ? "Today" : value.toLocaleDateString("en-IN",{weekday:"short",day:"numeric",timeZone:"UTC"})}
        </button>;
      })}
    </div>
    <div className="mt-5 grid gap-3 sm:grid-cols-2">
      <label className="text-sm font-semibold">Class filter<select disabled={!hydrated || state === "loading"} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-3" value={service} onChange={event => setService(event.target.value)}><option value="">All classes</option>{classes.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
      <label className="text-sm font-semibold">Teacher filter<select disabled={!hydrated || state === "loading"} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-3" value={teacher} onChange={event => setTeacher(event.target.value)}><option value="">All teachers</option>{teachers.map(name => <option key={name}>{name}</option>)}</select></label></div>
    {state === "loading" && <p className="mt-4" role="status">Checking classes…</p>}{state === "error" && <p className="mt-4" role="alert">The timetable could not be loaded. Choose another date to try again.</p>}
    {date && state === "ready" && (!visible.length ? <p className="mt-4">No classes match this date and filter.</p> : <ul className="mt-5 divide-y divide-[var(--border)]">{visible.map(({ service: item, slot }) => <li className="flex flex-wrap items-center justify-between gap-3 py-4" key={`${item.id}-${slot.batch_schedule_id}`}><div><p className="font-bold">{item.title}{item.is_free_demo ? " · Free demo" : ""}</p><p className="mt-1 text-sm">{displayTime(slot.start_time)}–{displayTime(slot.end_time)}{slot.teacher_name ? ` · ${slot.teacher_name}` : ""} · {slot.remaining_capacity} seats left</p></div>{slot.available ? <Link className="rounded-xl bg-[var(--brand)] px-4 py-3 text-sm font-bold text-white" href={`/${slug}/services/${item.id}?date=${date}&session=${slot.batch_schedule_id}`}>Book class</Link> : <span className="text-sm text-[var(--muted)]">Full or unavailable</span>}</li>)}</ul>)}
  </section>;
}
