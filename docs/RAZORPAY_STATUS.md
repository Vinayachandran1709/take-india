# Razorpay: what is ready and what is open

Written on 30 December 2026 for Release 3. Only typein's own Rs 1,999 subscription uses Razorpay.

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
No monthly charge has succeeded in Test Mode yet.

**What Razorpay must answer.**

1. Did the charge fail only because it was started before the first cycle date?
2. Will the first charge run by itself on the start date, without any action?
3. How can typein test one successful monthly charge now?

**Are live charges at risk?** Yes, until one monthly charge succeeds. typein never starts a charge
itself; Razorpay does this on the start date. If it fails, the business keeps access for 3 days and
is then locked. No customer booking money is involved.

**Until then.** If Razorpay is not ready, keep a paying business open with
`app.jobs.manual_access`. Every use on production needs the founder's approval.
