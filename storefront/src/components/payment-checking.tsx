import { rupees } from "@/lib/api";
import { waLink, whenText } from "@/lib/whatsapp";

export function PaymentChecking({ business, phone, vertical, service, day, start, name, amount, reference }: {
  business: string; phone?: string | null; vertical?: string | null; service: string;
  day: string; start: string; name?: string | null; amount: string; reference: string;
}) {
  const description = vertical === "BEAUTY_CLINIC" || vertical === "HEALTH_WELLNESS" ? "a visit" : service;
  const message = "Hi " + business + ", I paid " + rupees(amount) + " for " + description +
    " on " + whenText(day, start) + ". Name: " + (name ?? "") + ". Booking " + reference +
    ". I am sending the payment screenshot.";
  return <section className="mt-5 rounded-2xl border border-[var(--border)] bg-white p-5">
    <h2 className="text-xl font-bold">Payment sent for checking</h2>
    <p className="mt-3">{business} will check the payment and confirm your booking. Your time stays held.</p>
    {phone && <a className="mt-4 inline-block min-h-11 rounded-xl bg-[var(--brand)] px-4 py-3 font-bold text-white"
      href={waLink(phone, message)} target="_blank" rel="noopener noreferrer">Send payment screenshot on WhatsApp</a>}
  </section>;
}
