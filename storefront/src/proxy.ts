import { NextResponse, type NextRequest } from "next/server";

import {
  REFERRAL_COOKIE, REFERRAL_CREDIT, REFERRAL_ON, REFERRAL_PARAMETER, REFERRAL_SECONDS,
  readsCode, savedCode, validCode,
} from "@/lib/referral";

/** Keeps a partner's code for 60 days. A cookie set here also lasts that long in Safari. */
export function proxy(request: NextRequest) {
  const response = NextResponse.next();
  const code = request.nextUrl.searchParams.get(REFERRAL_PARAMETER);
  if (!REFERRAL_ON || !readsCode(request.nextUrl.pathname) || !validCode(code)) return response;
  const now = Math.floor(Date.now() / 1000);
  const saved = savedCode(request.cookies.get(REFERRAL_COOKIE)?.value, now);
  if (saved === code || (saved && REFERRAL_CREDIT === "first")) return response;
  const host = (request.headers.get("host") ?? "").split(":")[0];
  response.cookies.set(REFERRAL_COOKIE, `${code}.${now}`, {
    path: "/", maxAge: REFERRAL_SECONDS, sameSite: "lax", secure: request.nextUrl.protocol === "https:",
    // The sign-up page on app.typein.co reads it too.
    ...(/(^|\.)typein\.co$/.test(host) && { domain: "typein.co" }),
  });
  return response;
}

export const config = {
  matcher: [{ source: "/:path*", has: [{ type: "query", key: "referralCode" }] }],
};
