import { demoStore } from "@/lib/demo";
import { PUBLIC_PATHS } from "@/lib/site-config";

/** Partner links are off until the founder turns them on. */
export const REFERRAL_ON = process.env.NEXT_PUBLIC_AFFILIATE_TRACKING_ENABLED === "true";
/** 'first' or 'last' creator. Keep it equal to dashboard/src/lib/referral.ts; a test checks this. */
export const REFERRAL_CREDIT: "first" | "last" = "first";
export const REFERRAL_PARAMETER = "referralCode";
export const REFERRAL_COOKIE = "typein_ref";
export const REFERRAL_SECONDS = 60 * 24 * 60 * 60;
const CODE = /^[A-Za-z0-9_-]{1,64}$/;

export const validCode = (code: string | null): code is string => code !== null && CODE.test(code);

/** The saved code, unless it is wrong or older than 60 days. */
export function savedCode(value: string | undefined, now: number): string | null {
  const [code, seen, more] = (value ?? "").split(".");
  return more === undefined && validCode(code) && /^\d{1,12}$/.test(seen ?? "") && Number(seen) > now - REFERRAL_SECONDS
    ? code : null;
}

const plain = (path: string) => path.replace(/(.)\/$/, "$1");

/** Only marketing pages and the front page of a demo store read a code. Never a real store. */
export function readsCode(path: string): boolean {
  return PUBLIC_PATHS.some(known => known === plain(path)) || demoStore(plain(path).slice(1)) !== undefined;
}

/** Pages whose Start free trial links carry the code on. */
export function carriesCode(path: string): boolean {
  return readsCode(path) || demoStore(path.split("/")[1]) !== undefined;
}
