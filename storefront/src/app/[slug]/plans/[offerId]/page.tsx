import Link from "next/link";
import { notFound } from "next/navigation";

import { JoinPlanForm } from "@/components/plan-client";
import { getStorefront, rupees } from "@/lib/api";
import { merchantToday } from "@/lib/merchant-page";
import { getPlanOffers } from "@/lib/plans";

export const dynamic = "force-dynamic";

export default async function JoinPlanPage({ params }: PageProps<"/[slug]/plans/[offerId]">) {
  const { slug, offerId } = await params;
  const [store, plans] = await Promise.all([getStorefront(slug), getPlanOffers(slug)]);
  const offer = plans.find(item => item.id === offerId);
  if (!store) notFound();
  if (!offer) return <main className="mx-auto max-w-xl px-5 py-10">
    <h1 className="text-2xl font-bold">This plan is not available now.</h1>
    <Link className="mt-4 inline-block min-h-11 underline" href={"/" + encodeURIComponent(slug)}>
      Back to the store
    </Link>
  </main>;
  const today = store.merchant.today ?? merchantToday(store.merchant.timezone);
  const limit = new Date(today + "T00:00:00Z");
  limit.setUTCDate(limit.getUTCDate() + 14);
  return <main className="mx-auto max-w-xl px-5 py-10">
    <h1 className="text-3xl font-bold">{offer.name}</h1>
    <p className="my-3">{rupees(offer.price)} · {offer.services.map(service => service.title).join(", ")}</p>
    {store.merchant.accepting_bookings ? <JoinPlanForm slug={slug} business={store.merchant.business_name}
      offer={offer} today={today} latest={limit.toISOString().slice(0, 10)}
      pet={store.merchant.business_vertical === "PET_GROOMING"}
      gym={store.merchant.business_vertical === "GYM_FITNESS"}/> : <p>This business is not accepting bookings right now.</p>}
  </main>;
}
