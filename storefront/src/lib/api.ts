import type { Service, Storefront } from "./types";

export const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export function waitlistEndpoint(raw: string | undefined, bookingApi = apiBaseUrl): string | null {
  if (!raw?.trim()) return null;
  try {
    const url = new URL(raw.trim());
    const path = url.pathname.replace(/\/$/, "");
    const local = ["localhost", "127.0.0.1"].includes(url.hostname);
    if ((url.protocol !== "https:" && !(url.protocol === "http:" && local)) ||
        url.username || url.password || url.search || url.hash ||
        !["", "/api/v1"].includes(path) || url.origin === new URL(bookingApi).origin ||
        ["api.typein.co", "typein-v1-api-staging.up.railway.app"].includes(url.hostname)) return null;
    return `${url.origin}/api/v1/waitlist`;
  } catch {
    return null;
  }
}

export async function getStorefront(slug: string): Promise<Storefront | null> {
  const response = await fetch(`${apiBaseUrl}/storefront/${encodeURIComponent(slug)}`, {
    cache: "no-store",
  });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("The storefront is temporarily unavailable.");
  return response.json() as Promise<Storefront>;
}

export function rupees(value: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(Number(value));
}

export function servicePrice(service: Service): string {
  const variants = service.appointment_options?.variants ?? [];
  if (!variants.length) return rupees(service.price);
  const minimum = Math.min(Number(service.price), ...variants.map(item => Number(item.price)));
  return `From ${rupees(String(minimum))}`;
}
