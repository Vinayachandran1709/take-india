import { rupees } from "@/lib/api";

export function paymentChoice(now: number, total: number) {
  if (total === 0) return "Free, nothing to pay";
  if (now === 0) return "Pay at your visit";
  if (now >= total) return "Pay the full amount now to confirm";
  return "Pay " + rupees(String(now)) + " now, the rest at your visit";
}

export function PaymentTerms({ business, amount, rule, hours, cutoff, cancellationAllowed }: {
  business: string; amount: number; rule?: "REFUND_UNTIL" | "KEEP" | null; hours?: number | null;
  cutoff?: number | null; cancellationAllowed?: boolean;
}) {
  const payment = rupees(String(amount));
  return <div className="mt-3 space-y-1 text-sm">
    <p>{rule === "KEEP"
      ? "If you cancel, " + business + " keeps the " + payment + " you paid. You can still move your booking" + (cutoff == null ? "." : " until " + cutoff + " hours before.")
      : hours
        ? "If you cancel more than " + hours + " hours before, " + business + " returns the " + payment + " you paid. After that, the business may keep it."
        : "If you cancel, " + business + " returns the " + payment + " you paid."}</p>
    <p>If {business} cancels, your money is returned.</p>
    {cancellationAllowed === false && <p>To cancel, message the business.</p>}
  </div>;
}
