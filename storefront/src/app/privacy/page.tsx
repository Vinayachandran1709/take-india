import Link from "next/link";

import { LegalPage } from "@/components/legal-page";
import { SITE_CONFIG, publicMetadata } from "@/lib/site-config";

export const metadata = publicMetadata("Privacy", "How typein handles business, booking and early-access information.", "/privacy");

export default function PrivacyPage() {
  return <LegalPage eyebrow="Privacy" title="Privacy policy" intro="This page explains the information used to run typein and how to ask about or remove it." lastUpdated="19 December 2026">
    <section><h2>Information collected</h2><p>For business accounts, typein may receive an owner’s name, email address, phone number, business details, services and schedules. A business’s booking page collects customer names and phone numbers and the details needed to make and manage bookings. We may also hold details submitted for early access.</p></section>
    <section><h2>Who controls booking information</h2><p>Each business decides what services it offers and how it uses its customers’ booking information. The business controls that customer data; typein processes it on the business’s behalf to provide booking and scheduling software.</p></section>
    <section><h2>Why information is used</h2><p>Account and booking information is used to display booking pages, check availability, maintain schedules, manage bookings, support business accounts and respond to requests. Early-access details are used to contact people about typein on WhatsApp, as stated beside the form.</p></section>
    <section><h2>Website analytics</h2><p>We use Google Analytics through Google Tag Manager to understand visits to our marketing and policy pages. Google may use cookies and receive information such as the page address, browser and device type. We keep this tag off business booking pages, private booking management pages and the dashboard. <a href="https://policies.google.com/technologies/partner-sites">How Google uses data from partner sites</a>.</p></section>
    <section><h2>Messages</h2><p>We send account emails and consented WhatsApp booking updates. The booking-submit disclosure identifies the business and WhatsApp channel before you affirmatively confirm. We do not infer permission from a phone number alone, and you can ask the business to stop updates. Delivery is not guaranteed. If you message our shared number, we record event metadata and use a phone-derived identifier to limit replies directing you to the business. We do not save inbound message text.</p></section>
    <section><h2>Service providers</h2><p>We use Vercel and Railway for hosting, Neon for database storage, Cloudflare Turnstile for abuse prevention, Resend for email, Meta for WhatsApp and Razorpay for subscriptions. We share information needed to provide each service.</p></section>
    <section><h2>Retention</h2><p>{SITE_CONFIG.DATA_RETENTION} A business can ask about its own account data by email. Customers should first contact the business they booked with; typein can help route a privacy request.</p></section>
    <section><h2>Security</h2><p>Business account access requires login credentials. No internet service can guarantee absolute security. Please contact typein if you have a concern about information held in the service.</p></section>
    <section><h2>Your choices and requests</h2><p>Business owners can ask to access, correct or delete their information. People who joined early access can request removal of their waitlist details. Customers can request information about a booking through the relevant business or contact typein for assistance.</p></section>
    <section><h2>Privacy contact</h2><p>typein is owned and operated by {SITE_CONFIG.LEGAL_OPERATOR_NAME}.</p><p>Address: {SITE_CONFIG.LEGAL_ADDRESS}</p><p>Email: <a href={`mailto:${SITE_CONFIG.EMAIL}`}>{SITE_CONFIG.EMAIL}</a> | Phone: <a href={`tel:${SITE_CONFIG.PHONE.replace(/\s/g, "")}`}>{SITE_CONFIG.PHONE}</a> (see the <Link href="/contact">Contact page</Link>).</p></section>
  </LegalPage>;
}
