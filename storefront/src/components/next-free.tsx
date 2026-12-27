"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import { apiBaseUrl } from "@/lib/api";
import { displayTime } from "@/lib/time";

type Opening = { date: string; time: string };
type Openings = Record<string, Opening>;
const Context = createContext<{ today: string; openings: Openings }>({today:"", openings:{}});

export function NextFreeProvider({slug, today, enabled, children}:{
  slug: string; today: string; enabled: boolean; children: ReactNode;
}) {
  const [openings,setOpenings] = useState<Openings>({});
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    const expiry = window.setTimeout(() => controller.abort(), 1500);
    void fetch(`${apiBaseUrl}/storefront/${encodeURIComponent(slug)}/opening-times`, {
      signal: controller.signal, cache: "no-store",
    }).then(async response => {
      if (response.ok && !controller.signal.aborted) setOpenings(await response.json());
    }).catch(() => {}).finally(() => window.clearTimeout(expiry));
    return () => {window.clearTimeout(expiry); controller.abort();};
  },[slug,enabled]);
  return <Context.Provider value={{today,openings}}>{children}</Context.Provider>;
}

export function NextFree({id}:{id:string}) {
  const {today,openings} = useContext(Context);
  const value = openings[id];
  if (!value) return null;
  const date = value.date === today ? "Today" :
    new Date(value.date + "T12:00:00Z").toLocaleDateString("en-IN", {weekday:"short",day:"numeric",month:"short",timeZone:"UTC"});
  return <p className="mt-2 text-sm font-semibold">Next free: {date} {displayTime(value.time)}</p>;
}
