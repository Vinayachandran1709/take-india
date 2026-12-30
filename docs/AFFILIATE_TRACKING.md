# Partner links with ReferralRocket

A creator shares `https://typein.co/?referralCode=CODE`. typein keeps the code for 60 days, saves it
with a new business and tells ReferralRocket about the sign-up and the first real payment.
Everything is **off** until the founder writes **AFFILIATE TRACKING ON**.

## What happens

1. The code is read on the marketing pages, `/demo`, the front page of the nine demo stores and the
   sign-up page. Never on a real store, a booking page, a private link or inside the owner app.
2. After the email is confirmed, one `addParticipant` call is queued.
3. After a captured subscription payment, one `qualifyParticipant` call is queued. A trial, the Rs 5
   card check, a failed payment and access given by hand never count.
4. The owner-alert job sends the queue every 10 minutes, after the owner alerts. If ReferralRocket is
   down, sign-up, payment and booking go on and the call is sent later, up to 12 tries.
5. If an answer is lost during a sale call, typein asks ReferralRocket before it sends again.
6. ReferralRocket has no call to cancel a commission. The job reads recent payments at Razorpay once
   a day and emails the founder when one was refunded. It changes nothing at Razorpay.

Only the email address, the code and the amount are sent. The code never changes after sign-up.
If the new email address is the creator's own, the business is marked "check: own sign-up".
ReferralRocket gives no phone numbers, so a creator who uses another email cannot be found by phone.

## Settings

| Setting | Where | Value |
| --- | --- | --- |
| `AFFILIATE_TRACKING_ENABLED` | Railway: API and owner-alert job | `true` to turn on |
| `AFFILIATE_COMMISSION_MODE` | Railway: API | leave out, or `first_payment` |
| `AFFILIATE_CAMPAIGN_ID` | Railway: owner-alert job | campaign id from ReferralRocket |
| `AFFILIATE_API_KEY` | Railway: owner-alert job | ReferralRocket, Settings, API Key. Never in chat |
| `AFFILIATE_ALERT_EMAIL` | Railway: owner-alert job | the founder's address for refund emails |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Railway: owner-alert job | same as the API, only for the refund check |
| `NEXT_PUBLIC_AFFILIATE_TRACKING_ENABLED` | Vercel: store | `true`, then deploy again |
| `VITE_AFFILIATE_TRACKING_ENABLED` | Vercel: dashboard | `true`, then deploy again |

The first creator keeps the credit. To change this to the last creator, change `REFERRAL_CREDIT` in
`storefront/src/lib/referral.ts` and the same word in `dashboard/src/lib/referral.ts`. A test fails
if they differ.

## Numbers

`python -m app.jobs.affiliate_numbers`, or paste `backend/app/jobs/affiliate_numbers.sql` into the
Neon SQL Editor. Both only read.

`reports_waiting` counts sign-ups and sales that are not sent yet. A sale waits until its sign-up
was sent. After 3 days of waiting, Sentry gets one error for it, and the sale stays in the queue.
`reports_failed` counts reports that ReferralRocket refused. First correct the reason. Then the
founder can put refused sign-ups back in the queue with this command. It never repeats a sale:

```sql
UPDATE affiliate_deliveries SET status = 'queued', attempts = 0, next_attempt_at = now()
WHERE kind = 'signup' AND status = 'failed';
```

## Commission

The rule: Rs 1,000 for each of the first 6 captured monthly payments of a business, at most Rs 6,000.
Payment 7 and later earn nothing. A refunded payment does not count, so the next paid month takes its
place. A new subscription of the same business continues the count.

The same command shows it by creator code and month. For the Neon SQL Editor, paste
`backend/app/jobs/affiliate_commission.sql`. It only reads.

- Months follow the payment date in India.
- While tracking is on, the owner-alert job reads each partner payment at Razorpay once a day and
  marks it as refunded. A payment that was returned only in part also counts as refunded. This needs
  the two Razorpay settings above on that job.
- Wait two days after the end of a month before you pay, so late refunds are included.
- A refund after you paid a creator changes the numbers of the old month. Compare them with what you paid.
- Deleting a business also deletes its code, and its months leave the numbers. Save the numbers first.
- "check_own_sign_up" above 0 means: look at that creator before you pay.

## What their documents say (read on 30 December 2026)

- Sign-in: header `x-api-key`. The API needs their Pro plan.
- `amountPaid` is sent as text in rupees, such as `1999.00`. Their pages do not agree on text or number.

## Questions for support@referralrocket.io

1. Does a second `addParticipant` for the same email change the creator, fail, or do nothing?
2. Does each `qualifyParticipant` call make a new commission? Is this how to report later months?
3. Can a call be repeated safely after a lost answer? Is there a payment id field?
4. How do we cancel a commission after a refund, before and after the creator is paid?
5. Is `amountPaid` in rupees, and is it text or a number? Are decimals kept?
6. Which answers come for an unknown code, an unknown email, a wrong key and a paused campaign?
7. Do links to our own website use `?referralCode=`? One of their pages shows `?ref=`.
8. Does tracking work with server calls only, without their script?
9. Is there a test mode, and can the free plan use the API?
10. Can we find a creator by code, to stop own sign-ups?

Keep `AFFILIATE_COMMISSION_MODE` on `first_payment`. ReferralRocket then hears about the first payment
only. What each creator earns is worked out by typein, see Commission.
