"use client";

import { usePathname } from "next/navigation";

import { PUBLIC_PATHS } from "@/lib/site-config";

// The same layout also serves customer bookings and private management URLs.
export function MarketingTag() {
  const pathname = usePathname();
  if (!PUBLIC_PATHS.some((path) => path === pathname)) return null;

  // The ready-made component loads too early, so its lint hint does not apply here.
  return (
    // eslint-disable-next-line @next/next/next-script-for-ga
    <script
      id="typein-gtm-init"
      dangerouslySetInnerHTML={{
        // Loaded from here, not with <script src>: React would move that above the script
        // that takes a partner code out of the address.
        __html: `window.dataLayer = window.dataLayer || [];
function gtag(){dataLayer.push(arguments);}
gtag('js', new Date());
(function(){var s=document.createElement('script');s.async=true;
s.src='https://www.googletagmanager.com/gtm.js?id=GTM-W7N97WVJ';document.head.appendChild(s)})();`,
      }}
    />
  );
}
