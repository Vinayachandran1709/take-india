import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { DemoFrame } from "@/components/demo-frame";
import { PrivatePlanPanel } from "@/components/plan-client";
import { merchantToday } from "@/lib/merchant-page";
import { readPrivatePlan } from "@/lib/plans";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Your plan | typein", robots: { index: false, follow: false } };

export default async function PlanPage({ params }: PageProps<"/plan/[token]">) {
  const { token } = await params;
  const plan = await readPrivatePlan(token);
  if (!plan) notFound();
  const today = plan.today ?? merchantToday("Asia/Kolkata");
  return <DemoFrame demo={!!plan.demo_previews} slug={plan.slug}><main className="mx-auto max-w-xl px-5 py-10">
    <PrivatePlanPanel token={token} initial={plan} businessDay={today}/>
  </main></DemoFrame>;
}
