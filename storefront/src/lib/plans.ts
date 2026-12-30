import { apiBaseUrl } from "./api";
import type { DemoPreviews, PaymentInstructions } from "./types";

export type PlanOffer = {
  id: string; name: string; kind: "MONTHLY" | "SESSIONS"; price: string;
  months?: number; sessions?: number; valid_days?: number; services: { id: string; title: string }[];
};
export type PlanPayment = {
  payment?: PaymentInstructions | null; expires_at?: string | null; server_now: string; status: string;
};
export type PrivatePlan = {
  demo_previews?: DemoPreviews | null;
  name: string; business_name: string; person: string; customer_name: string; customer_phone: string;
  price: string; status: string; slug: string; today?: string; paid_till?: string; kind: PlanOffer["kind"];
  due?: { status: string } | null;
  sessions_left?: number; ends_on?: string; services: PlanOffer["services"];
  upcoming: { date: string; start_time: string; status: string; service: string }[];
  history: { date: string; start_time: string; status: string; service: string }[];
};

export async function getPlanOffers(slug: string): Promise<PlanOffer[]> {
  const result = await fetch(apiBaseUrl + "/storefront/" + encodeURIComponent(slug) + "/plans", { cache: "no-store" });
  return result.ok ? result.json() : [];
}

export async function readPrivatePlan(token: string): Promise<PrivatePlan | null> {
  const result = await fetch(apiBaseUrl + "/plans/" + encodeURIComponent(token), { cache: "no-store" });
  if (result.status === 404) return null;
  if (!result.ok) throw new Error("Plan temporarily unavailable");
  return result.json();
}
