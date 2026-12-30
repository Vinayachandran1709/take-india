import { NextFree, NextFreeProvider } from "@/components/next-free";
import { CommonQuestions } from "@/components/common-questions";
import Link from "next/link";
import Image from "next/image";
import type { Metadata } from "next";
import { ArrowRight, CalendarClock } from "lucide-react";
import { notFound, redirect } from "next/navigation";

import { DemoFrame } from "@/components/demo-frame";
import { StorefrontHeader } from "@/components/storefront-header";
import { getStorefront, rupees, servicePrice } from "@/lib/api";
import { demoPicture, demoStore } from "@/lib/demo";
import { getPlanOffers } from "@/lib/plans";
import { BusinessActions, BusinessDetails } from "@/components/business-details";
import { ClassTimetable } from "@/components/class-timetable";
import { businessJson, currentStoreAddress, merchantMetadata, merchantToday, publicImage, serviceTypeLabels } from "@/lib/merchant-page";

export const dynamic = "force-dynamic";

export async function generateMetadata({ params }: PageProps<"/[slug]">): Promise<Metadata> {
  const storefront = await getStorefront((await params).slug);
  return storefront ? merchantMetadata(storefront) : { title: "Business not found | typein", robots: { index: false } };
}

export default async function MerchantStorefront({ params, searchParams }: PageProps<"/[slug]">) {
  const { slug } = await params;
  const storefront = await getStorefront(slug);
  if (!storefront) notFound();
  const query = await searchParams;
  const today = storefront.merchant.today ?? merchantToday(storefront.merchant.timezone);
  const plans = await getPlanOffers(slug);
  if (storefront.merchant.slug !== slug) redirect(currentStoreAddress(storefront.merchant.slug, query));

  const demo = storefront.merchant.is_demo_store ? demoStore(slug) : undefined;
  return (
    <DemoFrame demo={storefront.merchant.is_demo_store} slug={slug}>
    <main className="min-h-screen pb-20">
      <StorefrontHeader storefront={storefront} />
      {!storefront.merchant.is_demo_store && <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: businessJson(storefront) }} />}
      {demo && <Image src={demoPicture(slug)} alt={demo.picture} width={1200} height={600} unoptimized loading="eager"
        className="mx-auto h-44 w-full max-w-5xl object-cover sm:h-72 sm:rounded-b-3xl" />}
      {publicImage(storefront.merchant.cover_image_url) && <div className="relative mx-auto h-48 max-w-5xl sm:h-64"><Image src={publicImage(storefront.merchant.cover_image_url)!} fill unoptimized referrerPolicy="no-referrer" alt={`${storefront.merchant.business_name} cover`} className="object-cover" sizes="(max-width: 1024px) 100vw, 1024px" /></div>}
      <section className={`mx-auto max-w-5xl px-5 sm:px-8 ${demo ? "py-6 sm:py-10" : "py-10 sm:py-14"}`}>
        <div className="max-w-2xl">
          {query.changed === "1" && <p role="status" className="mb-4 rounded-xl bg-[#fff7e8] p-3">This service has changed. Please choose again.</p>}
          <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">{demo?.line ?? "What can we help you with?"}</h1>
          <p className="mt-4 text-base leading-7 text-[var(--muted)]">Choose a service to see free times. If payment is needed now, your time is held for 15 minutes while you pay the business directly.</p>
        </div>
        {!storefront.merchant.accepting_bookings && <p role="status" className="mt-8 rounded-2xl border border-[#e6cf9b] bg-[#fff8e9] p-4 font-semibold text-[#614819]">This business is not accepting bookings right now.</p>}
        {plans.length > 0 && <section id="plans" className="my-6 grid gap-3">
          <h2 className="text-xl font-bold">Plans</h2>
          {plans.map(plan => <article className="rounded-2xl border border-[var(--border)] bg-white p-4 shadow-sm" key={plan.id}>
            <h3 className="font-semibold">{plan.name}</h3>
            <p>{rupees(plan.price)} · {plan.services.map(service => service.title).join(", ")}</p>
            <Link className="mt-2 inline-flex min-h-11 items-center font-bold text-[var(--brand)] underline" href={"/" + slug + "/plans/" + plan.id}>Join</Link>
          </article>)}
        </section>}
        {storefront.services.length === 0 ? (
          <div className="mt-10 rounded-3xl border border-dashed border-[var(--border)] p-10 text-center text-[var(--muted)]">No services are accepting bookings yet.</div>
        ) : (
          <NextFreeProvider slug={slug} today={today} enabled={storefront.merchant.accepting_bookings}>
          <div id="services" className="mt-10 scroll-mt-5 space-y-9">
            {storefront.categories.map((category) => (
              <section key={category}>
                <h2 className="text-lg font-bold">{category}</h2>
                <div className="mt-3 grid gap-3 md:grid-cols-2">
                  {storefront.services.filter((service) => service.category === category).map((service) => {
                    const source = publicImage(service.photos?.[0]?.thumb_url ?? null);
                    return (
                    <Link key={service.id} href={`/${slug}/services/${service.id}`} className="group rounded-3xl border border-[var(--border)] bg-white p-5 shadow-sm transition hover:-translate-y-0.5 hover:border-[var(--brand)] sm:p-6">
                      <div className="flex items-start justify-between gap-4"><span className="rounded-full bg-[var(--brand-soft)] px-3 py-1 text-xs font-semibold text-[var(--brand)]">{serviceTypeLabels[service.booking_mode]}</span><ArrowRight className="text-[var(--brand)] transition group-hover:translate-x-1" size={19} /></div>
                      {source && <Image src={source} alt={service.title + ", photo 1"} width={480} height={360}
                        unoptimized loading="lazy" className="mt-4 aspect-[4/3] w-full rounded-2xl object-cover" />}
                      <h3 className="mt-6 text-xl font-bold tracking-tight">{service.title}</h3>
                      {service.workshop_date && <p className="mt-2 font-semibold">
                        {new Date(service.workshop_date + "T12:00:00Z").toLocaleDateString("en-IN", {weekday:"long",day:"numeric",month:"long",timeZone:"UTC"})}
                      </p>}
                      <NextFree id={service.id}/>
                      {service.is_free_demo && <p className="mt-3 font-bold text-[var(--brand)]">Free demo class · one per person</p>}
                      <p className="mt-2 line-clamp-2 text-sm leading-6 text-[var(--muted)]">{service.description ?? "Reserve this service online."}</p>
                      <div className="mt-6 flex items-end justify-between"><span className="font-bold">{servicePrice(service)}</span><span className="flex items-center gap-1 text-xs text-[var(--muted)]"><CalendarClock size={14} />{service.duration_minutes ? `${service.duration_minutes} min` : service.booking_mode === "BATCH" ? "Scheduled class" : `${service.prep_lead_time_hours ?? 0}h notice`}</span></div>
                    </Link>
                    );
                  })}
                </div>
              </section>
            ))}
          </div>
          </NextFreeProvider>
        )}
        {storefront.merchant.accepting_bookings && <ClassTimetable slug={slug} services={storefront.services} today={today} lastDate={storefront.merchant.booking_window_end} timezone={storefront.merchant.timezone} />}
        <CommonQuestions questions={storefront.faqs} />
        <BusinessDetails storefront={storefront} />
      </section>
      <BusinessActions merchant={storefront.merchant} bookHref="#services" />
    </main>
    </DemoFrame>
  );
}
