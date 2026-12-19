"use client";

import { usePathname } from "next/navigation";

import { PUBLIC_PATHS } from "@/lib/site-config";

// The same layout also serves customer bookings and private management URLs.
export function MarketingTag() {
  const pathname = usePathname();
  if (!PUBLIC_PATHS.some((path) => path === pathname)) return null;

  return (
    <>
      <script async src="https://www.googletagmanager.com/gtm.js?id=GTM-W7N97WVJ" />
      <script
        id="typein-gtm-init"
        dangerouslySetInnerHTML={{
          __html: `window.dataLayer = window.dataLayer || [];
function gtag(){dataLayer.push(arguments);}
gtag('js', new Date());`,
        }}
      />
    </>
  );
}
