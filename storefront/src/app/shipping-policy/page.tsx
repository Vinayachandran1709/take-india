import Link from "next/link";

import { LegalPage } from "@/components/legal-page";
import { SITE_CONFIG, publicMetadata } from "@/lib/site-config";

export const metadata = publicMetadata("Shipping policy", "typein provides online software and does not ship physical goods.", "/shipping-policy");

export default function ShippingPolicyPage() {
  return <LegalPage eyebrow="Digital service" title="Shipping policy" intro="typein provides online booking software. We do not sell or ship physical goods.">
    <section><h2>Online access</h2><p>The software is accessed online through a business account and booking pages. No physical delivery, courier service or shipping charge applies.</p></section>
    <section><h2>Services booked with a business</h2><p>Each business is responsible for delivering its own services and communicating its arrangements to customers. See our <Link href="/terms">Terms of service</Link> and <Link href="/refund-policy">Refund & Cancellation policy</Link>.</p></section>
    <section><h2>Contact</h2><p>{SITE_CONFIG.TRADE_NAME} is operated by {SITE_CONFIG.OPERATOR_NAME}, an individual. For questions, contact <a href={`mailto:${SITE_CONFIG.EMAIL}`}>{SITE_CONFIG.EMAIL}</a> or visit our <Link href="/contact">Contact page</Link>.</p></section>
  </LegalPage>;
}
