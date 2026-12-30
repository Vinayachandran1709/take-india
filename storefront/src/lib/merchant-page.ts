import type { Metadata } from "next";
import { SITE_CONFIG } from "./site-config";
import type { Storefront } from "./types";

export const serviceTypeLabels = { APPOINTMENT: "Appointment", BATCH: "Class", CUSTOM_ORDER: "Request" };

export const verticalNames: Record<string, string> = { SALON: "Salon", BRIDAL_STUDIO: "Bridal studio",
  NAIL_STUDIO: "Nail studio", YOGA_DANCE: "Yoga or dance studio", BEAUTY_CLINIC: "Beauty clinic",
  HEALTH_WELLNESS: "Health and wellness clinic", EDUCATION: "Tuition or music classes",
  GYM_FITNESS: "Gym or fitness trainer", PET_GROOMING: "Pet grooming",
  REPAIRS: "Repair service", PROFESSIONAL: "Consultant or professional" };

export function merchantToday(timezone: string) {
  const parts = new Intl.DateTimeFormat("en-US", { timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
  const part = (type: string) => parts.find(item => item.type === type)?.value;
  return `${part("year")}-${part("month")}-${part("day")}`;
}

export function publicImage(value: string | null) {
  try {
    const url = new URL(value ?? "");
    const loopback = url.protocol === "http:" && ["127.0.0.1", "localhost"].includes(url.hostname);
    return (url.protocol === "https:" || loopback) && !url.username && !url.password ? url.href : null;
  }
  catch { return null; }
}

export function directions(merchant: Storefront["merchant"]) {
  if (merchant.maps_url) return merchant.maps_url;
  const query = [merchant.address,merchant.area,merchant.city].filter(Boolean).join(", ");
  if (!query && !merchant.google_place_id) return null;
  const params = new URLSearchParams({ api: "1", query: query || merchant.business_name });
  if (merchant.google_place_id) params.set("query_place_id", merchant.google_place_id);
  return `https://www.google.com/maps/search/?${params}`;
}

export function merchantMetadata(storefront: Storefront, service?: Storefront["services"][number]): Metadata {
  const m = storefront.merchant;
  const title = service ? `${service.title} · ${m.business_name}` : m.business_name;
  const description = service?.description || `Book ${verticalNames[m.business_vertical ?? ""]?.toLowerCase() || "services and classes"} with ${m.business_name}${m.city ? ` in ${m.city}` : ""}. View availability and booking policies.`;
  const url = `${SITE_CONFIG.SITE_URL}/${encodeURIComponent(m.slug)}${service ? `/services/${service.id}` : ""}`;
  const image = publicImage(m.cover_image_url) || publicImage(m.logo_url);
  return { title: `${title} | typein`, description, ...(m.is_demo_store ? { robots: { index: false, follow: false } } : {}), alternates: { canonical: url },
    openGraph: { title, description, url, type: "website", ...(image ? { images: [image] } : {}) } };
}

export function businessJson(storefront: Storefront) {
  const m = storefront.merchant;
  const days = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  return JSON.stringify({ "@context": "https://schema.org", "@type": "LocalBusiness", name: m.business_name,
    url: `${SITE_CONFIG.SITE_URL}/${encodeURIComponent(m.slug)}`, telephone: m.phone_number || undefined,
    image: publicImage(m.cover_image_url) || publicImage(m.logo_url) || undefined,
    address: m.address ? { "@type": "PostalAddress", streetAddress: m.address, addressLocality: m.city || undefined } : undefined,
    openingHoursSpecification: (storefront.hours ?? []).filter(day => !day.is_closed).map(day => ({
      "@type": "OpeningHoursSpecification", dayOfWeek: days[day.day_of_week], opens: day.open_time?.slice(0, 5), closes: day.close_time?.slice(0, 5) })),
  }).replace(/</g, "\\u003c");
}

export function currentStoreAddress(
  slug: string, query: Record<string, string | string[] | undefined>, serviceId?: string,
) {
  const base = "/" + encodeURIComponent(slug) + (serviceId ? "/services/" + encodeURIComponent(serviceId) : "");
  const params = new URLSearchParams();
  for (const [name, values] of Object.entries(query)) {
    for (const value of Array.isArray(values) ? values : values === undefined ? [] : [values]) {
      params.append(name, value);
    }
  }
  return params.size ? base + "?" + params.toString() : base;
}
