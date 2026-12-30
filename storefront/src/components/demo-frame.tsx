import { demoColours } from "@/lib/demo";
import { SITE_CONFIG } from "@/lib/site-config";

/** Adds the demo bar and the store's own colour. A real store is returned unchanged. */
export function DemoFrame({ demo, slug, children }: { demo?: boolean; slug: string; children: React.ReactNode }) {
  if (!demo) return children;
  return <div style={demoColours(slug)}>
    <aside aria-label="Demo store" className="sticky top-0 z-30 flex flex-wrap items-center justify-center gap-x-4 bg-[#18231d] px-4 text-sm text-white">
      <span className="py-1.5">Demo store. Bookings here are not real.</span>
      <a className="flex min-h-11 items-center font-bold underline" href={SITE_CONFIG.SIGNUP_URL}>Start free trial</a>
    </aside>
    {children}
  </div>;
}
