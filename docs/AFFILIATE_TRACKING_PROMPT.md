# typein: affiliate tracking with ReferralRocket

Add this to Release 3. The permissions, limits, test rules and staging steps in `docs/RELEASE_3_PROMPT.md` apply here too. Work in the same worktree and branch, `claude/release-3`. Write to the founder in simple English.

**When:** after the other build sections of Release 3 and before the final checks. If the Release 3 migration has not been run on staging yet, add the new columns to it. If it has, use the next free migration number.

Save this file as `docs/AFFILIATE_TRACKING_PROMPT.md` and add one checklist line for each point below.

---

## 1. Goal

A creator shares `https://typein.co/?referralCode=CODE`. A business owner opens it, looks around, signs up and later pays the subscription. ReferralRocket must show the sign-up under that creator, and the sale only after a real subscription payment.

## 2. Keep the code from visit to sign-up

1. Read `referralCode` on the public marketing pages, on `/demo`, on the nine demo stores and on the sign-up page. **Never** on a real business store, a booking page, a private link or inside the dashboard.
2. Accept only 1 to 64 letters, digits, `-` and `_`. Ignore everything else without an error.
3. Keep it with its date in a first-party cookie for `typein.co` and `app.typein.co`, for 60 days. The first creator keeps the credit until it expires. Put this choice in one setting, so the founder can change it to "last creator".
4. All **Start free trial** links keep working when cookies are blocked: pass the code in the link to the sign-up page.
5. Do not load a ReferralRocket script on any page. The server talks to ReferralRocket.
6. Remove the code from the address before the marketing tag stores the page address, if this is possible without breaking the page.

## 3. Save it with the business

1. At sign-up, save the code and the date on the business. After that it never changes.
2. An existing account that opens a creator link later gets no code.
3. Demo stores never get a code and never count as a sale.
4. If the email or phone of the new account belongs to the creator, mark it "check: own sign-up". Do not block the sign-up.

## 4. Tell ReferralRocket

Read the present ReferralRocket API documentation first. The page known today names:
- `POST https://app.referralrocket.io/api/v1/addParticipant` with `id` (campaign), `email`, `referredByCode`
- `POST https://app.referralrocket.io/api/v1/qualifyParticipant` with `id`, `email`, `amountPaid`

It does not explain the sign-in method. Find it in their documentation, or tell the founder exactly what to ask their support. Do not guess.

1. After the email address is confirmed: `addParticipant`.
2. After a **real, captured** subscription payment that the existing Razorpay webhook has checked: `qualifyParticipant` with the amount. A trial, a mandate check payment, a failed payment or access given by hand never counts.
3. Find out how they want later monthly payments to be reported, and whether a second call for the same person makes a second commission. Build `AFFILIATE_COMMISSION_MODE` with `first_payment` (default) and `every_payment`. Leave `every_payment` off until this is confirmed.
4. Refund or payment reversal: find out how to cancel the commission. If there is no way, email the founder.
5. Send only the email address, the code and the amount. Never customers, bookings, phone numbers or business data. Send nothing at all for businesses without a code.
6. Queue each call in the same transaction as the event, with a unique key. Retry temporary errors. A problem at ReferralRocket never blocks a sign-up, a payment or a booking.
7. Do **not** connect a second Razorpay webhook and do not change Razorpay.
8. Settings: `AFFILIATE_TRACKING_ENABLED` (false by default), campaign id and API key from the environment. The founder enters the key himself. Never print it.

## 5. Privacy page

Add in simple words: if someone comes through a partner link, typein keeps the partner code for 60 days. If they sign up, typein shares their email address, the code and the subscription payment amount with ReferralRocket to pay the partner. Add ReferralRocket to the service providers. Add one short line beside the sign-up button only when a code is present: "You came through a partner link. We share your email with our partner programme to credit them."

## 6. Numbers for the founder

One read-only command and one SQL query for the Neon SQL Editor: code, sign-ups, setups finished, businesses with a first booking, paying businesses, amount paid. No customer data. The founder can compare it with ReferralRocket each month before paying.

## 7. Tests

1. Link → home page → pricing → sign-up → code saved. Also through `/demo` and a demo store, and with cookies blocked.
2. Wrong, very long and script-like codes are ignored.
3. A second creator link does not replace the first one. An expired code is not used.
4. No code on a real store, booking page, private link or in logs.
5. Sign-up sends one call. The same Razorpay event twice sends one sale. A trial sends no sale.
6. ReferralRocket down: sign-up and payment work, and the call is sent later.
7. On staging, use a test campaign and a test creator, if the founder has made them. Otherwise use a fake server and say so.

## 8. Report

Add to the Release 3 report: what is tracked, each test with PASS or FAIL, open questions for ReferralRocket support, and what the founder must enter where. Production needs GO LIVE, and tracking stays off until the founder writes **AFFILIATE TRACKING ON**.
