"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";

import {
  REFERRAL_COOKIE, REFERRAL_ON, REFERRAL_PARAMETER, carriesCode, readsCode, savedCode, validCode,
} from "@/lib/referral";
import { SITE_CONFIG } from "@/lib/site-config";

type Kept = Window & { typeinReferral?: string };

// Runs before the marketing tag, so the tag never sees the code in the address.
const TAKE_CODE = `(function(){try{var u=new URL(location.href),c=u.searchParams.get("${REFERRAL_PARAMETER}");
if(c===null)return;window.typeinReferral=c;u.searchParams.delete("${REFERRAL_PARAMETER}");
history.replaceState(history.state,"",u.pathname+u.search+u.hash)}catch(e){}})()`;

export function ReferralTag() {
  const pathname = usePathname();
  if (!REFERRAL_ON || !readsCode(pathname)) return null;
  return <script id="typein-referral" dangerouslySetInnerHTML={{ __html: TAKE_CODE }} />;
}

function cookieCode(): string | null {
  try {
    const value = document.cookie.split("; ").find(part => part.startsWith(REFERRAL_COOKIE + "="));
    return savedCode(value?.slice(REFERRAL_COOKIE.length + 1), Date.now() / 1000);
  } catch { return null; }
}

/** Adds the code to a Start free trial link when it is used, so it also works without cookies. */
function addCode(event: Event) {
  if (!carriesCode(location.pathname)) return;
  const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>("a[href]") : null;
  const saved = cookieCode();
  const code = saved ?? (window as Kept).typeinReferral ?? null;
  if (!link || !validCode(code)) return;
  const target = new URL(link.href);
  const signup = target.origin + target.pathname === SITE_CONFIG.SIGNUP_URL;
  if (!signup && (saved || target.origin !== location.origin || !readsCode(target.pathname))) return;
  target.searchParams.set(REFERRAL_PARAMETER, code);
  link.href = target.href;
}

export function ReferralLinks() {
  useEffect(() => {
    if (!REFERRAL_ON) return;
    const events = ["click", "auxclick", "contextmenu"] as const;
    events.forEach(name => document.addEventListener(name, addCode, true));
    return () => events.forEach(name => document.removeEventListener(name, addCode, true));
  }, []);
  return null;
}
