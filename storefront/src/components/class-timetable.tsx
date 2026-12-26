"use client";
import { displayTime } from '@/lib/time';
import { useHydrated } from '@/lib/use-hydrated';


import axios from "axios";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiBaseUrl } from "@/lib/api";
import type { Availability, AvailabilitySlot, Service } from "@/lib/types";

export function ClassTimetable({ slug, services, today, lastDate, timezone }: { slug: string; services: Service[]; today: string; lastDate?: string | null; timezone: string }) {
  const hydrated = useHydrated();
  const [date, setDate] = useState("");
  const [service, setService] = useState("");
  const [teacher, setTeacher] = useState("");
  const [state, setState] = useState<"loading" | "ready" | "error">("ready");
  const [rows, setRows] = useState<{ service: Service; slot: AvailabilitySlot }[]>([]);
  useEffect(() => {
    if (!date) return;
    const controller = new AbortController();
    Promise.all(services.filter(item => item.booking_mode === "BATCH").map(async item => {
      const { data } = await axios.get<Availability>(`${apiBaseUrl}/storefront/${encodeURIComponent(slug)}/available-slots`, {
        params: { service_id: item.id, date }, signal: controller.signal,
      });
      return data.available_slots.map(slot => ({ service: item, slot }));
    })).then(items => { if (!controller.signal.aborted) { setRows(items.flat().sort((a, b) => a.slot.start_time.localeCompare(b.slot.start_time))); setState("ready"); } })
      .catch(() => { if (!controller.signal.aborted) setState("error"); });
    return () => controller.abort();
  }, [date, services, slug]);
  const classes = services.filter(item => item.booking_mode === "BATCH");
  if (!classes.length) return null;
  const teachers = [...new Set(rows.map(item => item.slot.teacher_name).filter((item): item is string => Boolean(item)))].sort();
  const visible = rows.filter(item => (!service || item.service.id === service) && (!teacher || item.slot.teacher_name === teacher));
  return <section className="mt-10 rounded-3xl border border-[var(--border)] bg-white p-5 sm:p-7"><h2 className="text-xl font-bold">Class timetable</h2><p className="mt-2 text-sm text-[var(--muted)]">Live times and seats in {timezone}.</p>
    <div className="mt-5 grid gap-3 sm:grid-cols-3"><label className="text-sm font-semibold">Class date<input className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-3" disabled={!hydrated || state === "loading"} type="date" min={today} max={lastDate ?? undefined} value={date} onChange={event => { setDate(event.target.value); setRows([]); setState(event.target.value ? "loading" : "ready"); setTeacher(""); }} /></label>
      <label className="text-sm font-semibold">Class filter<select disabled={!hydrated || state === "loading"} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-3" value={service} onChange={event => setService(event.target.value)}><option value="">All classes</option>{classes.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
      <label className="text-sm font-semibold">Teacher filter<select disabled={!hydrated || state === "loading"} className="mt-2 h-12 w-full rounded-xl border border-[var(--border)] px-3" value={teacher} onChange={event => setTeacher(event.target.value)}><option value="">All teachers</option>{teachers.map(name => <option key={name}>{name}</option>)}</select></label></div>
    {state === "loading" && <p className="mt-4" role="status">Checking classes…</p>}{state === "error" && <p className="mt-4" role="alert">The timetable could not be loaded. Choose another date to try again.</p>}
    {date && state === "ready" && (!visible.length ? <p className="mt-4">No classes match this date and filter.</p> : <ul className="mt-5 divide-y divide-[var(--border)]">{visible.map(({ service: item, slot }) => <li className="flex flex-wrap items-center justify-between gap-3 py-4" key={`${item.id}-${slot.batch_schedule_id}`}><div><p className="font-bold">{item.title}{item.is_free_demo ? " · Free demo" : ""}</p><p className="mt-1 text-sm">{displayTime(slot.start_time)}–{displayTime(slot.end_time)}{slot.teacher_name ? ` · ${slot.teacher_name}` : ""} · {slot.remaining_capacity} seats left</p></div>{slot.available ? <Link className="rounded-xl bg-[var(--brand)] px-4 py-3 text-sm font-bold text-white" href={`/${slug}/services/${item.id}?date=${date}&session=${slot.batch_schedule_id}`}>Book class</Link> : <span className="text-sm text-[var(--muted)]">Full or unavailable</span>}</li>)}</ul>)}
  </section>;
}
