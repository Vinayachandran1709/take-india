import type { MetadataRoute } from "next";

import { PUBLIC_PATHS, SITE_CONFIG } from "@/lib/site-config";
import { apiBaseUrl } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const pages: MetadataRoute.Sitemap = PUBLIC_PATHS.map((path) => ({
    url: `${SITE_CONFIG.SITE_URL}${path === "/" ? "" : path}`,
    changeFrequency: path === "/" ? "monthly" : "yearly",
    priority: path === "/" ? 1 : 0.5,
  }));
  for (let offset = 0; offset < 49500; offset += 500) {
    const response = await fetch(`${apiBaseUrl}/storefront?offset=${offset}&limit=500`, { cache: "no-store" });
    if (!response.ok) throw new Error("Public page index temporarily unavailable");
    const { slugs } = await response.json() as { slugs: string[] };
    pages.push(...slugs.filter(slug => /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug)).map(slug => ({ url: `${SITE_CONFIG.SITE_URL}/${encodeURIComponent(slug)}`, changeFrequency: "weekly" as const, priority: 0.7 })));
    if (slugs.length < 500) break;
  }
  return pages;
}
