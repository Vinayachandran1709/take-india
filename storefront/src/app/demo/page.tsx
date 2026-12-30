import Image from "next/image";
import { ArrowRight } from "lucide-react";

import { PublicShell } from "@/components/public-shell";
import { DEMO_STORES, demoPicture } from "@/lib/demo";
import { SITE_CONFIG, publicMetadata } from "@/lib/site-config";

export const metadata = publicMetadata("See how your store can look",
  "Try nine demo stores for salons, studios, gyms and clinics. Make a demo booking in two minutes.", "/demo");

export default function DemoPage() {
  return <PublicShell>
    <section className="site-container page-hero">
      <h1>See how your store can look.</h1>
      <p>Open a store like yours and make a demo booking. Nothing is real and you pay nothing.</p>
      <div className="hero-actions justify-center"><a className="site-button site-button-primary" href={SITE_CONFIG.SIGNUP_URL}>Start free trial</a></div>
    </section>
    <section aria-label="Demo stores" className="site-container grid gap-5 pb-20 sm:grid-cols-2 lg:grid-cols-3">
      {/* A plain link loads a new page, so the marketing tag stops here. */}
      {DEMO_STORES.map((store, index) => <a key={store.slug} href={`/${store.slug}`}
        className="group flex flex-col overflow-hidden rounded-3xl border border-[var(--border)] bg-white shadow-sm">
        <Image src={demoPicture(store.slug)} alt={store.picture} width={1200} height={600} unoptimized
          loading={index < 3 ? "eager" : "lazy"} className="aspect-[2/1] w-full object-cover" />
        <span className="flex flex-1 flex-col p-5">
          <span className="text-lg font-bold">{store.name}</span>
          <span className="mt-1 text-sm leading-6 text-[var(--muted)]">{store.tries}</span>
          <span className="mt-auto flex min-h-11 items-center gap-1 pt-3 font-bold" style={{ color: store.brand }}>
            Open this store <ArrowRight aria-hidden="true" size={17} /></span>
        </span>
      </a>)}
    </section>
  </PublicShell>;
}
