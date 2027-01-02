# Razorpay: what is ready and what is open

Written on 30 December 2026 for Release 3, updated on 1 January 2027. Only typein's own Rs 1,999 subscription uses Razorpay.

## Check the setup

`python -m app.jobs.check_razorpay` prints only yes or no and changes nothing. It checks the key, the
key secret, the webhook secret, the plan at Rs 1,999 a month and access to Subscriptions.

Razorpay must send these events to `https://api.typein.co/api/v1/webhooks/razorpay`:

- `subscription.authenticated`
- `subscription.activated`
- `subscription.charged`
- `subscription.pending`
- `subscription.halted`
- `subscription.paused`
- `subscription.resumed`
- `subscription.cancelled`
- `subscription.completed`

## Open ticket 22448753

**What is known.** In Test Mode a card was approved with Rs 5, and that Rs 5 was returned. The first
monthly charge was then started by hand in the Razorpay dashboard on 19 December. It failed. Razorpay
said the amount allowed for the current cycle was exceeded. The subscription was due to start on
17 January, so the charge was tried before its first cycle.

**What is not known.** Nobody has confirmed the reason. The early date is a likely clue, not a proof.
On 1 January 2027 a first charge of Rs 1,999 succeeded in Test Mode for a business whose trial had
already ended. A first charge that Razorpay starts by itself when a trial ends is not proven yet.

On 2 January 2027 at 10:34 AM, almost 10 hours after the trial of staging business Razorpay Test B
ended, Razorpay had not started its first charge: no order, no payment and no event. Razorpay's pages
give no time for the first charge. They say that a card charge can follow 36 hours after the notice, and
that a Test Mode card can be charged again only within 3 days of the approval.

**What Razorpay must answer.**

1. Did the charge fail only because it was started before the first cycle date?
2. Will the first charge run by itself on the start date, without any action?
3. How can typein test one successful monthly charge now?

**Are live charges at risk?** Yes, until one charge at the end of a trial succeeds by itself. typein never starts a charge
itself; Razorpay does this on the start date. If it fails, the business keeps access for 3 days and
is then locked. If it is late, an approved business also keeps access for 3 days after its trial. No customer booking money is involved.

## Open: the confirmation after payment

On 1 January 2027 Razorpay's window returned a signature that the saved test secret does not explain,
for both test payments. The same secret works for requests, and the formula is the documented one. The
test key had been replaced shortly before. On 2 January 2027 the same thing happened on production with
the live key, for the first live approval. The webhook of that approval arrived and was accepted.
Razorpay support confirmed that the formula is right. The reason is not known.

When the confirmation does not match, typein now asks Razorpay whether the saved subscription is
approved, and accepts the confirmation only then. The log names a safe reason: `signature_differs`,
`subscription_id_differs`, `saved_secret_has_spaces` or `other_order`.

The webhook, not this confirmation, gives access. When the confirmation is refused, the Billing page
now reads the real state for a few seconds and warns only if the payment did not arrive.

## Until the ticket is closed

If Razorpay is not ready, keep a paying business open with
`app.jobs.manual_access`. Every use on production needs the founder's approval.
