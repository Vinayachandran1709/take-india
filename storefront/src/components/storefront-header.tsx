import Link from "next/link";
import Image from "next/image";
import { MapPin, Sparkles } from "lucide-react";

import type { Storefront } from "@/lib/types";
import { publicImage, verticalNames } from "@/lib/merchant-page";

export function StorefrontHeader({ storefront }: { storefront: Storefront }) {
  return (
    <header className="border-b border-[var(--border)] bg-white/80 backdrop-blur">
      <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-5 py-4 sm:px-8">
        <Link href={`/${storefront.merchant.slug}`} className="flex min-w-0 flex-1 items-center gap-3">
          <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-[var(--brand)] text-white">
            {publicImage(storefront.merchant.logo_url) ? <Image src={publicImage(storefront.merchant.logo_url)!} width={44} height={44} unoptimized referrerPolicy="no-referrer" alt="" className="size-11 rounded-2xl object-cover" /> : <Sparkles aria-hidden="true" size={20} />}
          </span>
          <span className="min-w-0">
            <span className="block [overflow-wrap:anywhere] text-2xl font-bold tracking-tight sm:text-3xl">
              {storefront.merchant.business_name}
            </span>
            {storefront.merchant.address && <span className="flex items-start gap-1 text-xs text-[var(--muted)]">
              <MapPin aria-hidden="true" size={12} className="shrink-0" />
              <span className="[overflow-wrap:anywhere]">{storefront.merchant.address}</span>
            </span>}
          </span>
        </Link>
        {verticalNames[storefront.merchant.business_vertical ?? ""] && <span className={`${storefront.merchant.is_demo_store ? "hidden sm:inline" : ""} shrink-0 rounded-full bg-[var(--brand-soft)] px-3 py-1.5 text-xs font-semibold text-[var(--brand)]`}>
          {verticalNames[storefront.merchant.business_vertical ?? ""]}
        </span>}
      </div>
    </header>
  );
}
