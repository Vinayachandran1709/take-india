import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { BookingForm } from "@/components/booking-form";
import { DemoFrame } from "@/components/demo-frame";
import { getStorefront } from "@/lib/api";
import { merchantToday } from "@/lib/merchant-page";
import { readPrivatePlan } from "@/lib/plans";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Book with your plan | typein", robots: { index: false, follow: false } };

export default async function PlanBookingPage({ params }: PageProps<"/plan/[token]/book/[serviceId]">) {
  const { token, serviceId } = await params;
  const plan = await readPrivatePlan(token);
  if (!plan || plan.status !== "ACTIVE" || !plan.services.some(service => service.id === serviceId)) notFound();
  const store = await getStorefront(plan.slug);
  const service = store?.services.find(item => item.id === serviceId);
  if (!store || !service) notFound();
  const today = store.merchant.today ?? merchantToday(store.merchant.timezone);
  return <DemoFrame demo={store.merchant.is_demo_store} slug={plan.slug}><main className="mx-auto max-w-xl px-5 py-10">
    <h1 className="mb-4 text-3xl font-bold">Book {service.title} with your plan</h1>
    <BookingForm demo={store.merchant.is_demo_store} slug={plan.slug} service={service} businessName={plan.business_name}
      businessVertical={store.merchant.business_vertical} minDate={today}
      maxDate={store.merchant.booking_window_end} initialDate="" initialSession=""
      privatePlan={{ token, name: plan.customer_name, phone: plan.customer_phone }}/>
  </main></DemoFrame>;
}
