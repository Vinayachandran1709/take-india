import { CommonQuestions } from "@/components/common-questions";
import { ArrowLeft, BadgeIndianRupee, Clock3 } from "lucide-react";
import Link from "next/link";
import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";

import { BookingForm } from "@/components/booking-form";
import { DemoFrame } from "@/components/demo-frame";
import { ServicePhotos } from "@/components/service-photos";
import { StorefrontHeader } from "@/components/storefront-header";
import { getStorefront, servicePrice } from "@/lib/api";
import { getPlanOffers } from "@/lib/plans";
import { BusinessActions } from "@/components/business-details";
import { currentStoreAddress, merchantMetadata, merchantToday, serviceTypeLabels } from "@/lib/merchant-page";

export const dynamic = "force-dynamic";

export async function generateMetadata({ params }: PageProps<"/[slug]/services/[serviceId]">): Promise<Metadata> {
  const { slug, serviceId } = await params;
  const storefront = await getStorefront(slug);
  const service = storefront?.services.find(item => item.id === serviceId);
  return storefront && service ? merchantMetadata(storefront, service) : { title: "Service not found | typein", robots: { index: false } };
}

export default async function ServicePage({
  params,
  searchParams,
}: PageProps<"/[slug]/services/[serviceId]">) {
  const { slug, serviceId } = await params;
  const storefront = await getStorefront(slug);
  if (!storefront) notFound();
  const service = storefront.services.find((item) => item.id === serviceId);
  const query = await searchParams;
  if (!service && query.again === "1") redirect(currentStoreAddress(storefront.merchant.slug, { changed: "1" }));
  if (!service) notFound();
  if (storefront.merchant.slug !== slug) redirect(currentStoreAddress(storefront.merchant.slug, query, serviceId));
  const plans = (await getPlanOffers(slug)).filter(plan => plan.services.some(item => item.id === service.id));
  const today = merchantToday(storefront.merchant.timezone);
  const options = service.appointment_options;
  const previousAddons = Array.isArray(query.addon) ? query.addon : typeof query.addon === "string" ? [query.addon] : [];
  const variant = query.again === "1" ? options?.variants.find(option => option.id === query.variant)?.id : null;
  const addonGroups = new Set<string>();
  const addOns = query.again === "1" ? (options?.add_ons ?? []).filter(option => {
    if (!previousAddons.includes(option.id)) return false;
    const group = option.exclusive_group?.toLowerCase();
    if (group && addonGroups.has(group)) return false;
    if (group) addonGroups.add(group);
    return true;
  }).slice(0, 3).map(option => option.id) : [];
  const staff = query.again === "1" && storefront.merchant.show_staff_to_customers !== false
    && typeof query.staff === "string" ? query.staff : "";
  const date = typeof query.date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(query.date) && query.date >= today && !Number.isNaN(Date.parse(query.date)) && new Date(query.date).toISOString().slice(0, 10) === query.date ? query.date : "";

  return (
    <DemoFrame demo={storefront.merchant.is_demo_store} slug={slug}>
    <main className="min-h-screen pb-20">
      <StorefrontHeader storefront={storefront} />
      <div className="mx-auto max-w-5xl px-5 py-8 sm:px-8 sm:py-12">
        <Link href={`/${slug}`} className="inline-flex items-center gap-2 text-sm font-semibold text-[var(--brand)]"><ArrowLeft size={16} /> All services</Link>
        <div className="mt-6 grid gap-8 lg:grid-cols-[0.8fr_1.2fr] lg:items-start">
          <section className="lg:sticky lg:top-8">
            <span className="rounded-full bg-[#fff1d7] px-3 py-1 text-xs font-semibold uppercase tracking-wide text-[#80570f]">{serviceTypeLabels[service.booking_mode]}</span>
            <ServicePhotos title={service.title} photos={service.photos ?? []} />
            <h1 className="mt-5 text-4xl font-bold tracking-[-0.04em]">{service.title}</h1>
            {service.is_free_demo && <p className="mt-3 font-bold text-[var(--brand)]">Free demo class · one free trial per person</p>}
            <p className="mt-4 leading-7 text-[var(--muted)]">{service.description ?? "Choose an available time and confirm your booking."}</p>
            <div className="mt-7 flex flex-wrap gap-3 text-sm font-semibold">
              <span className="flex items-center gap-2 rounded-xl border border-[var(--border)] bg-white px-3 py-2"><BadgeIndianRupee size={17} />{servicePrice(service)}</span>
              <span className="flex items-center gap-2 rounded-xl border border-[var(--border)] bg-white px-3 py-2"><Clock3 size={17} />{service.duration_minutes ? `${service.duration_minutes} minutes` : service.booking_mode === "CUSTOM_ORDER" ? `${service.prep_lead_time_hours ?? 0}h lead time` : "Fixed schedule"}</span>
            </div>
            {plans.length > 0 && <div className="mt-4"><h2 className="font-bold">Plans</h2>
              {plans.map(plan => <Link key={plan.id} className="block py-2 underline"
                href={"/" + slug + "/plans/" + plan.id}>{plan.name} · Join</Link>)}
            </div>}
            <p className="mt-6 text-sm leading-6 text-[var(--muted)]">{storefront.merchant.customer_cancellations_allowed === false ? "Customer cancellation is unavailable. Rescheduling is subject to the applicable cutoff and availability; contact the business for help." : storefront.merchant.change_cutoff_hours == null ? `Cancellation ${service.allow_cancellations ? `requires more than ${service.cancel_cutoff_hours} hours' notice` : "requires owner action"}. Rescheduling ${service.reschedule_cutoff_hours == null ? "requires owner action" : `requires more than ${service.reschedule_cutoff_hours} hours' notice`}.` : `Customer cancellation/rescheduling requires more than ${storefront.merchant.change_cutoff_hours} hours' notice. At the cutoff or later, contact the owner.`} All times are in {storefront.merchant.timezone}.</p>
          </section>
          {storefront.merchant.accepting_bookings ? <BookingForm demo={storefront.merchant.is_demo_store} otherServices={storefront.services} advanceRule={storefront.merchant.advance_rule} refundHours={storefront.merchant.advance_refund_hours} cutoff={storefront.merchant.change_cutoff_hours} cancellationAllowed={storefront.merchant.customer_cancellations_allowed} slug={slug} service={service} businessName={storefront.merchant.business_name} businessPhone={storefront.merchant.phone_number} businessVertical={storefront.merchant.business_vertical} minDate={today} maxDate={storefront.merchant.booking_window_end} initialSelection={{ variant_id: variant ?? null, add_on_ids: addOns, additional_service_ids: [] }} initialStaff={staff} initialDate={date || service.workshop_date || ""} initialSession={typeof query.session === "string" ? query.session : ""} /> : <p role="status" className="rounded-3xl border border-[#e6cf9b] bg-[#fff8e9] p-6 font-semibold text-[#614819]">This business is not accepting bookings right now.</p>}
        </div>
        <CommonQuestions questions={storefront.faqs} />
      </div>
      <BusinessActions merchant={storefront.merchant} bookHref="#booking-form" />
    </main>
    </DemoFrame>
  );
}
