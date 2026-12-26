# typein Stage 1: finish everything in one run

Packages 1 to 5 are built and reviewed. This document finishes the rest of Stage 1: the corrections in section C, then packages 6 to 15, then the completeness check in section D. When you are done, nothing from Stage 1 may be left except the founder's own steps outside the code.

This document is complete on its own. Where it differs from `docs/STAGE_1_CODEX_PROMPT.md`, **this document wins**. The rules, shared formats and package 1 to 5 details in the older file still apply.

---

## A. How to run this

### A1. Start

- Work only in the worktree `C:\Users\vinayachandran\Documents\Codex\typein-stage-1`, branch `codex/stage-1`. Expected latest commit: `c902280999bb6dae61b681e0938aa2b46160505e`. Do not edit files in `C:\Github_folder\take-india`.
- Save this file as `docs/STAGE_1_FINAL_PROMPT.md`. Create `docs/STAGE_1_CHECKLIST.md` (section D1). Commit both before other work.
- Confirm a clean tree, one Alembic head `10ac00000007`, and that Docker is running.

### A2. Keep going until everything is done

- This is one continuous job. **Do not stop after a package, do not ask whether to continue, and do not send partial reports.** Finish a part, run its tests, commit, tick the checklist and start the next part at once.
- Commit each part separately (`stage-1(NN): title`). This is only for safety; it is not a stopping point.
- If your context is compacted or restarted, re-read this file, `docs/STAGE_1_CHECKLIST.md` and `git log`, then continue from the first unticked item. Do not repeat finished work.
- If one part is blocked, record it, finish every other part, then return to it.
- The founder's permission covers every local step in this document, including starting and removing the disposable local containers made by the existing scripts. You do not need to ask again.
- A real blocker is only one of these: data would be lost, security would be weakened, a secret is needed, or a tool stays unavailable after three separate attempts. A failing test, a design question or a large change is not a blocker.
- Send one final report (section F) only when section D is fully complete. If the platform forces you to stop earlier, write the exact next checklist item so that the word "Continue" is enough to resume.

### A3. Rules

- **No creative decisions.** Use the exact text, fields and rules here. Reuse the nearest existing component and classes. No new colours, fonts, animation or UI library.
- Main controls: at least 44 px high, visible label, keyboard use, and correct at 360 px width.
- Every owner query filters by `merchant.id`. Lock order: merchant, booking, customer. Never hold a database lock during a network call.
- If something conflicts with the code, choose the smallest change that gives the described behaviour and list it under Deviations.
- Not allowed: push, merge, deploy; changes in Railway, Vercel, Neon, Meta, Cloudflare, GoDaddy or Razorpay; migrations on any shared database; real messages, emails or payments; opening, printing or committing secrets; weakening, skipping or deleting tests.
- The two R2 buckets and the four Meta templates already exist. Do not create or edit them. Keep `OWNER_ALERT_TEMPLATE_SET` at `v1`.
- In `e2e/standing-local.cjs`, only `FULL_SCHEMA_HASH` may change, and only if the migration changes. The migration `10ac00000007` is not applied anywhere shared, so correct that file if needed; do not add another migration.
- The release check rejects the number 30 written next to the word "day" or "days" anywhere in source or docs.
- Update every fake API, seed script, fixture and mock (`e2e/mock-api.mjs`, `scripts/seed_pilot_sandbox.py`, `e2e/full/helpers.mjs`) as fields and endpoints change.

---

## B. Where things stand

| Part | State |
|---|---|
| 1 Database, 2 Booking page, 3 Contact check, 4 Owner alerts, 5 Customer messages | Built and reviewed. Needs only the corrections in section C |
| 12 Permission and public copy, 13 Links | Partly built. Each package says what is left |
| 6, 7, 8, 9, 10, 11, 14, 15 | Not started |
| R2 buckets, Meta templates | Exist already. Nothing to create |

Order of work: section C → packages 6 to 15 → section D → section E → report.

---

## C. Corrections to packages 1 to 5. Do these first

1. **Rule on the wrong model.** In `models/entities.py`, the check `buffer_minutes BETWEEN 0 AND 120` was added to `BatchSchedule`, which has no such column. Move it to `Booking`. The migration is correct. Add a test that every Stage 1 check constraint sits on the right table. Also compare SQLAlchemy metadata with the migrated disposable database for all Stage 1 tables and columns, and fix real differences in type, null rule, default, index or constraint.
2. **Alert job result.** `jobs/owner_alerts.py` returns exit code 1 whenever `failed` is above 0. An unconfirmed number, an expired alert or an already answered payment is handled normally, so Railway would show false failures. Return 1 only when a fallback email could not be sent. Report separate counts: `sent`, `queued`, `emailed`, `resolved`, `email_unconfirmed`, `skipped`, `reminders_created`. In `--check-config` also report `whatsapp_configured` (true or false).
3. **Email while holding a lock.** `send_fallback()` keeps the alert row locked while it sends the email. Claim it in a short transaction with `locked_until = now + 2 minutes`, commit, send the email with the same idempotency key, then save `email_sent_at` and clear the lock in a second transaction. If the email fails, clear the lock so the next job run can try again. Two workers must never send twice.
4. **Copy in the message sheet.** Without a task, "Copy message" gives no feedback, and with a task the sheet closes at once. New behaviour: copying always shows "Message copied." and keeps the sheet open; the task is marked OPENED. "Open WhatsApp" marks the task and closes the sheet, with or without a task. "Not needed" marks the task and closes it.
5. **Sheet disappearing.** `MessagesToSend` returns nothing when `total` becomes 0, which also removes an open sheet. Keep the open `MessageSheet` mounted until the owner closes it.
6. **Send again.** After "Open WhatsApp", an owner who did not press send in WhatsApp has no way back. Add `last_message_kind` to `OwnerBooking`: the newest task's kind for that booking, ignoring SUPERSEDED tasks, returned only if `message_allowed` is still true for it. When there is no PENDING task and `last_message_kind` exists, the card shows "Send message again", which opens the same sheet for that kind. Load it in the existing query, not once per row.
7. **Sheet at the screen edge.** On a phone the dialog touches both sides. Use `m-auto w-[calc(100%-2rem)] max-w-lg` and limit its height to the screen, with scrolling inside.
8. **Cancel a booking whose payment is being checked.** The API supports it but the card hides it. Show "Cancel booking" also for PAYMENT_UNDER_REVIEW, with the same three choices.
9. **Agenda links.** Use React Router `Link` instead of `<a href>` for links inside the dashboard, so the page does not reload. "View intake answers in Bookings" must open that booking.
10. **Phone codes.** A new phone code must make the merchant's older unused phone codes invalid, as already done for email.
11. **Manage page.** Date and time are shown twice. Replace the Date and Time rows with one row "When": `{whenText} to {end time}`. Use the same format on the booking result screen.
12. **Wrong times when an owner moves a booking.** `OwnerReschedule` calls the public store endpoint. That ignores the booking's own length (options and combined services), does not exclude the booking itself, and shows no times for a fixed staff member when staff are hidden from customers. Add `GET /merchants/me/bookings/{booking_id}/available-slots?date=` for appointments and classes, with the same calculation as the customer manage endpoint: saved duration, permitted staff, exclude this booking. The owner sees staff names. `OwnerReschedule` uses only this endpoint; remove the `slug` property from it, `BookingCard` and their callers when no longer used.

Test each correction, including two workers on item 3 and combined services with hidden staff on item 12.

---

## Remaining packages

## Package 6. Payment screen that works on every phone

**Why:** NPCI limits on app-to-app UPI payments to personal and unverified accounts can make the "Pay with UPI app" button fail even when the UPI ID is correct. Copying the UPI ID must therefore be the main way. The button is an extra.

**Backend**

- `ManageBookingResponse` and the booking result keep working for holds created before this change.
- `upi_uri()` gets an optional `transaction_reference`. When given, add `tr` = the booking reference with everything except letters and digits removed. The QR keeps the current parameters without `tr`.
- `payment_instructions(booking, merchant)` (callers: two in `confirmed_bookings.py`, one in `manage.py`): `upi_uri` is set only when `merchant.upi_button_enabled` is true **and** `booking.payment_upi_id == merchant.upi_id`; otherwise null. Change the response type to allow null. Update every caller.
- `upi_button_enabled` is accepted by `PATCH /merchant/me`. Turning it on without a valid UPI ID: 400. Changing or clearing `upi_id` sets it to false automatically.
- `PaymentClaimRequest.transaction_reference`: remove spaces, make uppercase, allow empty, else must match `^[A-Z0-9]{6,35}$`. Message: "Enter the 12-digit UPI Ref No or UTR from your UPI app, or leave this empty."
- `OwnerBooking.reference_used_before: bool`: true when another booking of the same merchant has the same reference. Get this for a page of bookings with one query.

**Storefront `payment-panel.tsx`, in this exact order:**

1. Heading: "Pay {amount} to confirm"
2. "Pay directly to {payee name}. Your time is held for {mm:ss}."
3. Read-only UPI ID with a primary button "Copy UPI ID"
4. Amount with a button "Copy amount" (copy `500` or `500.50`, without ₹ or commas)
5. Only when `upi_uri` is present: link "Pay with UPI app". After it is tapped, always show: "Nothing opened, or the payment failed? Copy the UPI ID and pay in your UPI app."
6. Steps: "1. Copy the UPI ID. 2. Open GPay, PhonePe, Paytm or any UPI app and pay {amount}. 3. Come back here and tap I've paid."
7. `<details>` with summary "Paying from another phone? Scan the QR": the QR image. Show "Save QR" only when the amount is ₹2,000 or less.
8. Input: "UPI Ref No or UTR (optional)". Help: "It is the 12-digit number shown after you pay."
9. Button "I've paid"
10. "{business} checks the payment and then confirms your booking. typein does not collect or return this money."

Copy buttons show "UPI ID copied." or "Amount copied.". If copying fails, select the text and show "Press and hold to copy."

After "I've paid", on both the result screen and the manage page: heading "Payment sent for checking", text "{business} will check the payment and confirm your booking. Your time stays held.", and a primary link "Send payment screenshot on WhatsApp" → "Hi {business}, I paid {amount} for {service} on {when}. Name: {name}. Booking {reference}. I am sending the payment screenshot." A screenshot never confirms a booking. This replaces the current PAYMENT_UNDER_REVIEW text on the result screen and `"Payment under review. Please wait…"` on the manage page. After "I've paid" on the manage page, update the page without a full reload.

Keep the expired state as it is. Add `business_phone`, `business_vertical` and `customer_name` to `ManageBookingResponse` for these links.

**Dashboard `UpiSettings.tsx`**, new block "Pay with UPI app button":

- Text: "Customers can always copy your UPI ID. This button also opens their UPI app, but some UPI apps block it for some accounts. Test it before you turn it on."
- "On a phone, pay ₹1 from a different bank account."
- Link "Test with ₹1" (`upi://pay` with the saved UPI ID, `am=1.00`, `tn=typein test`), shown only when a UPI ID is saved.
- Checkbox "The ₹1 reached my account" and a button "Turn on the button", disabled until ticked. When on, show "The button is on." and "Turn off".

`UpiSettings` heading becomes "UPI payments" and the text above the form: "Customers pay you directly. Check your bank or UPI app before you accept a payment."

`BookingCard`: if `reference_used_before`, warning box: "This UPI reference was also used on another booking. Check carefully."

**Tests:** button hidden by default; changing the UPI ID turns it off; an old hold with the previous UPI ID has no button; `tr` only in the button link; reference cleaning; duplicate warning stays inside one tenant; ₹2,000 shows "Save QR" and ₹2,000.01 does not; copy failure.

---

## Package 7. How customers pay, and the rule if they cancel

### 7a. Payment choice per service

`payment_mode`: `NONE` = pay at the visit. `ADVANCE` = a fixed amount now. `FULL` = the full price now.

- Helper `effective_payment_mode(service)`: use the column; if NULL, work it out from the amounts as in the migration backfill.
- `advance_token_amount` stays in step, so existing code keeps working: `NONE` → 0; `FULL` → equal to `price`; `ADVANCE` → more than 0 and not above the price.
- `ServiceCreate` and `ServiceUpdate` accept `payment_mode`. If a request sends only `advance_token_amount`, derive the mode. If the price changes on a FULL service, update the amount too. FULL with price 0 is rejected: "Set a price before asking for full payment." Free demo always becomes NONE.
- The check "Each variant price must cover the configured advance" applies only to ADVANCE.
- `resolve_appointment`: NONE adds 0, ADVANCE adds that service's advance, FULL adds that service's price (the chosen variant plus its add-ons). Add these across combined services and never exceed the total.
- `ensure_advance_ready` and the "Remove advances first" check in `update_merchant` apply to ADVANCE and FULL.
- Return `payment_mode` in `ServiceOut` and `PublicServiceOut`.

Dashboard: replace the "UPI advance" field in Create a service, `ServicePricingEditor` and onboarding with a select "How do customers pay?": "At the visit", "A fixed advance now (UPI)", "The full amount now (UPI)". Show "Advance amount (₹)" only for the second choice. Onboarding shows the UPI ID and payee name fields for the second and third choices.

Storefront service page, below the price: "Pay at your visit", "Pay {advance} now, the rest at your visit", or "Pay the full amount now to confirm". If the customer chose a variant or combined services, use the amounts from the current quote. The home page text of a store: "Choose a service to see free times. If payment is needed now, your time is held for 15 minutes while you pay the business directly."

### 7b. One rule for the money if the customer cancels

| Rule | Meaning |
|---|---|
| `REFUND_UNTIL` + hours | The money is returned if the customer cancels more than that many hours before. After that the business may keep it. 0 hours = always returned |
| `KEEP` | The business may keep it if the customer cancels. The customer can still move the booking |

If the **business** cancels, the money is always due back, or both agree on a new time.

- Settings, inside "Direct UPI advances": replace the retain checkbox with two radio buttons under "If a customer cancels after paying": "Return the money if they cancel more than [hours] hours before" and "Do not return the money. They can still move the booking." Note below: "If you cancel, you must return the money or agree on a new time."
- `PATCH /merchant/me` accepts `advance_rule` and `advance_refund_hours`. Keep `retain_advance` in step for older code: true when the rule is KEEP, or when hours are above 0. If only the old `retain_advance` is sent, map true → KEEP and false → REFUND_UNTIL with 0 hours.
- On every booking with an online payment, copy the rule and hours to `booking.advance_rule` and `booking.advance_refund_hours`. Later changes by the owner do not affect old bookings.
- Customer agreement: when the rule is KEEP or hours are above 0, the tick box is required and the API returns the existing `POLICY_REQUIRED` error without it. `retention_disclosed` records it. With 0 hours, show the text without a tick box.
- Replace `retain_advance` in `PublicMerchantOut`, the service page and `BookingForm` with `advance_rule` and `advance_refund_hours`. Update every test that sends or reads the old checkbox.
- In `customer_messages.refund_text`, change the KEEP text to: "As per the rule you accepted, the payment is not returned."
- `can_retain(booking)` takes the merchant timezone. Keep all existing conditions, and add: rule is KEEP (or NULL with `retention_disclosed`), or the rule is REFUND_UNTIL and the time between `cancelled_at` and the start is not more than the agreed hours. Update every caller. `cancelled_by_customer` is now also true for "The customer asked to cancel".
- Dashboard card: rename "No refund due (retained per policy)" to "Keep the money (customer accepted this rule)".

Text shown before payment, on the service page and the manage page:

- KEEP: "If you cancel, {business} keeps the {amount} you paid. You can still move your booking until {cutoff} hours before."
- Above 0 hours: "If you cancel more than {N} hours before, {business} returns the {amount} you paid. After that, the business may keep it."
- 0 hours: "If you cancel, {business} returns the {amount} you paid."
- Always add: "If {business} cancels, your money is returned."
- Tick box: "I understand and agree."
- Leave out "until {cutoff} hours before" if the merchant has no single cutoff. If online cancellation is off, add "To cancel, message the business."

**Tests:** all modes with variants, add-ons and combined services; old requests without `payment_mode`; both rules on each side of the hour limit; exactly at the limit; business cancellation can never be retained; settings changes do not affect old bookings.

---

## Package 8. Reminders for unchecked payments

`owner_alerts.py` already has the `OWNER_PAYMENT_REMINDER` template and skips a reminder when the payment was answered. Nothing creates reminders yet. Add `create_payment_reminders(db, now)` and call it at the start of `--deliver-due`. The dry run reports how many would be created and writes nothing.

Created only by the job in Package 4, for bookings with status PAYMENT_UNDER_REVIEW and advance status CLAIMED:

- First reminder: at least 30 minutes after `payment_claimed_at`.
- Second and last reminder: at least 3 hours after `payment_claimed_at` **and** at least 2 hours 30 minutes after the first reminder was created.
- No reminders from 9:00 PM to 8:00 AM in the merchant's timezone. They become due after 8:00 AM.
- Skip bookings that have already started.
- Check the status again when creating and again just before sending. If the owner has already answered, do not send; set `failed` with `error_code="resolved"` and send no email.
- If a retry of a reminder falls between 9:00 PM and 8:00 AM, move `next_attempt_at` to 8:00 AM. Other alerts are sent at any hour.
- Use the two dedupe keys, so two job runs at once cannot create the same reminder twice.
- Never cancel, confirm or release a booking automatically.

Agenda: put payments waiting for a check at the very top. Heading "Payments to check ({total})", each row showing customer, amount, service, when and time since the claim, linking to the booking. This replaces the current single amber link.

**Tests:** 29 and 30 minutes, 3 hours, night hours, a claim at 10 PM, payment answered between creation and sending, never a third reminder.

---

## Package 9. Booking time rules

New Settings section "Booking times" (`BookingRules.tsx`), saved through `PATCH /merchant/me`:

| Label | Field | Choices |
|---|---|---|
| Show start times every | `slot_interval_minutes` | 15, 30, 60 minutes |
| Customers must book at least | `min_notice_minutes` | No limit (0), 1 hour, 2 hours, 4 hours, 12 hours, 1 day, 2 days before |
| Gap after each appointment | `buffer_minutes` | None, 5, 10, 15, 20, 30, 45, 60 minutes |
| Customers can book up to | `booking_window_days` | 14, 30, 60, 90, 180, 365, followed by the words "days ahead" as separate text |

Help: "When you add a booking yourself, only the gap applies. Class times come from your class timetable."

The release check rejects the number 30 written directly next to the word "day" or "days". Build that option from a number array, and never write that phrase in source, tests or docs.

**Rules**

- Add `booking_rules(merchant)`, which reads the four values safely with defaults 30, 60, 0, 90.
- **Interval:** start times run from each opening time in steps of the interval, not in steps of the service length. The full service must fit before closing. Change the loop in `appointment_availability` and pass the interval to `on_slot_grid` in `appointment_values` and `move_booking`.
- **Gap:** saved on the booking as `buffer_minutes` for APPOINTMENT bookings, at creation. Two appointments clash when `existing.start < new.end + new.gap` **and** `existing.end + existing.gap > new.start`. The gap may run past closing time. It applies between appointments only; class checks (`teacher_reserved`, `teacher_is_free`) are unchanged. Change both `has_overlap` and the lists inside `appointment_availability`. In SQL, compare minutes, for example `extract(epoch from end_time)/60 + buffer_minutes`. Do not add an interval to a `time` column; it wraps at midnight. `payments/reconciliation.py` keeps working with a default gap of 0.
- When a booking moves, it keeps its own saved gap.
- **Minimum notice:** only for customers, only for APPOINTMENT. Apply it in the list of times, at booking and when a customer moves a booking. Error 409 `TOO_SOON`: "That time is too soon. Please choose a later time."
- **How far ahead:** only for customers, all modes. Later dates return no times. Booking or moving there gives 409 `TOO_FAR`: "Bookings are open only up to {date}. Please choose an earlier date."
- Bookings and moves made by the owner skip notice and how-far-ahead, but never skip overlap, gap, closures or staff hours. Give `appointment_availability` and `move_booking` an explicit `customer: bool` argument. The owner's slot endpoints (`/merchants/me/available-slots` and the new one from correction 12) pass false. Pass it through `service_availability` and `get_availability` too.
- The owner may still choose any future time that is on the interval grid and free.
- Return `min_notice_minutes` and `booking_window_days` in the public merchant. Set the `max` date on the booking form, class timetable and manage page.
- Existing bookings stay valid when settings change.

**Required test example:** open 10:00–20:00, 90-minute service, 30-minute interval → 18 start times, first 10:00, last 18:30. With a 15-minute gap and a booking 10:00–11:30 that has that gap, the next free start is 12:00. With another booking at 14:00, 12:00 is free and 12:30 is not.

When a customer opens the form and today has no times left, show: "No times left on this date. Please choose another date." Existing saved test data must set the interval it expects instead of depending on the service length.

Also test: split hours, combined services, two staff, hidden staff, an unpaid hold, today's notice across midnight, timezone, owner and customer differences, and that the list and the booking API always agree.

---

## Package 10. Photo upload

Buckets `typein-media-staging` and `typein-media-production` exist and are private. No key exists yet, and you must not ask for one. Build and test with a fake S3 server or client. Use the S3 region `auto` and signature version 4.

Add `boto3` and `Pillow` to `requirements.txt`, pinned to the current stable versions that support Python 3.13.

New file `services/media.py`. Storage is any S3-compatible service; the founder will use Cloudflare R2. **The buckets are private.** The typein API shows the photos itself, so no storage domain, DNS change or public bucket is needed. Run storage calls and image work in a thread so they do not block the server.

- Accept JPEG, PNG and WebP. Maximum 10 MB: read at most 10 MB + 1 byte. Trust the decoded format, not the file name or content type.
- Reject images above 40 million pixels, animated images, and anything Pillow cannot fully open.
- Correct the rotation from EXIF, convert to RGB (transparent areas become white), then save as WebP **without EXIF or location data**: large = longest side 1600 px, quality 82; small = longest side 480 px, quality 78. Never enlarge.
- Keys: `m/{merchant_id}/{random uuid}-large.webp` and `-small.webp`. Headers: `image/webp` and `public, max-age=31536000, immutable`.
- Image address saved in the database: `{media base}/{merchant_id}/{random uuid}-large.webp` (and `-small.webp`), where media base is `media_public_base_url`, or `{public_api_url}/api/v1/media` when that setting is empty.
- Save to storage first, then the database. If the database fails, delete the new files. When replacing or deleting, remove old files only after commit; failure to remove is logged without details and does not fail the request.
- Any of the four storage settings (endpoint, bucket, access key id, secret access key) missing → 503 `MEDIA_UNAVAILABLE` "Photo upload is not ready yet. You can use an image link for now." Everything else keeps working.

**Public photo address**, in a separate router with no sign-in and no billing check: `GET` and `HEAD /api/v1/media/{merchant_id}/{file_name}`

- `merchant_id` must be a UUID, and `file_name` must match `^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}-(large|small)\.webp$`. Anything else: 404. Build the storage key only from these checked parts, so no other object in the bucket can ever be read.
- Read the object from private storage in a thread and return it. Never redirect to storage or reveal its address.
- Headers: `Content-Type: image/webp`, `Cache-Control: public, max-age=31536000, immutable`, `ETag`, `X-Content-Type-Options: nosniff`, `Cross-Origin-Resource-Policy: cross-origin`. Return 304 when `If-None-Match` matches.
- Missing object: 404 with `Cache-Control: no-store`. Storage error or missing settings: 503 with `Cache-Control: no-store`. Set a storage timeout of 5 seconds.
- Photos stay visible when the owner's subscription is locked, like the rest of the store.

**Owner endpoints** in new `api/v1/media.py` (billing access required, CSRF as for other owner requests):

- `POST /merchants/me/media`: multipart `file`, `purpose` (`LOGO`, `COVER`, `SERVICE`), `service_id` for SERVICE.
  - LOGO and COVER: one each. A new one replaces the old one and sets `merchant.logo_url` or `cover_image_url` to the large URL.
  - SERVICE: up to 4 per service. A fifth: 409 `PHOTO_LIMIT` "You can add up to 4 photos. Remove one first."
- `DELETE /merchants/me/media/{id}`: for LOGO and COVER, also clear the merchant field if it still points to that image.
- `GET /merchants/me/media`: list, with `service_id`.
- `PUT /merchants/me/services/{service_id}/photos/order`: list of ids; the first photo is the main one.

Errors: 400 `INVALID_IMAGE` "Choose a JPG, PNG or WebP photo under 10 MB." Limit uploads to 60 per hour per merchant.

`ServiceOut` and `PublicServiceOut` get `photos: [{id, url, thumb_url, width, height}]`, loaded with one query for all services.

**Dashboard:** component `PhotoPicker.tsx`, `accept="image/jpeg,image/png,image/webp"`. It shows the small image, "Add photo", "Replace" or "Remove", "Uploading…" and errors.

- Settings section "Logo and cover". Keep the two URL fields under `<details>` with summary "Use an image link instead", with their own button "Save image links". `saveProfile` must no longer send `logo_url` or `cover_image_url`; otherwise an old form value would overwrite a newly uploaded photo. When an owner saves a different link, remove the uploaded photo it replaces, after commit.
- Each service: section "Photos ({n} of 4)", with "Make main photo" and "Remove". Help: "Use your own work. Ask the customer before you use a photo that shows them."

**Storefront:** the service card shows the main photo (small version) above the title, full card width, `aspect-[4/3] object-cover rounded-2xl`, lazy loading. The service page shows the main photo large, with the others in a horizontal scroll row; tapping one makes it the large photo. Alt text: "{service title}, photo {n}". No photos → today's layout. Use `next/image` with `unoptimized`, like existing images. Reject non-HTTPS URLs with `publicImage()`, except `http://127.0.0.1` and `http://localhost`, so the local browser tests can show photos.

The founder must be able to test on staging: a wrong or missing key must show the 503 message, never a crash. Add `python -m app.jobs.check_media --check-config` (reports only which settings are present) and `--round-trip` (writes, reads and deletes one small test object, refused unless `--confirm-bucket` repeats the bucket name). It prints PASS or FAIL and no secret.

**Tests:** the public photo address with a good key, a bad name, a path trick such as `../`, a missing photo, 304 and storage failure; fake storage only; wrong type with a correct name; broken file; size limits; EXIF and GPS removed; rotation; limit of 4 under two requests at once; another tenant; missing settings; files cleaned up when the database fails; saving the profile after an upload keeps the new logo and cover.

---

## Package 11. Common questions

- `GET /merchants/me/faqs` → list. `PUT /merchants/me/faqs` → replaces the whole list in one transaction. Maximum 12. Question 3–120 characters, answer 2–500. Trim, reject blank and duplicate questions (ignoring case). Fields: `question`, `answer`, `is_active`; the order in the list is the display order.
- Add `faqs: [{question, answer}]` (active only) to `StorefrontResponse`.
- Storefront: section "Common questions" after the services and timetable and before `BusinessDetails`. Use `<details>` and `<summary>`. Plain text only, keep line breaks. Hide the section when empty. Also show it on the service page, below the booking form.
- Dashboard: new page `/dashboard/questions`, menu label "Questions", using the question-mark circle icon from the existing `lucide-react` package (`CircleQuestionMark`, or `CircleHelp` if that is the exported name). Heading "Common questions". Text: "Answers show on your store. You can also copy one to reply in WhatsApp or Instagram." Each row: question, answer, "Show on store" checkbox, "Move up", "Move down", "Remove", "Copy reply". Buttons "Add question" and "Save". Warn before leaving with unsaved changes.
- "Copy reply" copies the answer, a blank line, then `Book here: {store link}`.
- "Suggested questions": tapping one adds the question with an empty answer. Never invent an answer. Hide questions already in the list.

Suggested for everyone: "Where are you, and is there parking?", "How early should I come?", "How do I pay?", "Can I change or cancel my booking?"

| Business type | More suggestions |
|---|---|
| SALON | "Do you serve women, men and children?", "Is the price different for long hair?", "Which products do you use?" |
| NAIL_STUDIO | "Do you remove old gel or extensions?", "Can I bring a design photo?", "Is nail art extra?" |
| BRIDAL_STUDIO | "Do you offer a trial?", "Do you come to the venue?", "Are hairstyling and draping included?", "How early should I book for a wedding?" |
| YOGA_DANCE | "Can beginners join?", "Can I try one class first?", "What should I wear or bring?", "Which age groups can join?" |
| BEAUTY_CLINIC | "Do I need a consultation first?", "Who will I see at my visit?", "How should I prepare for my visit?" |
| HEALTH_WELLNESS | "Do I need to bring reports?", "Who will I see at my visit?", "How long is a visit?" |

**Tests:** limits, order, hidden questions, HTML shown as plain text, another tenant, copy text.

---

## Package 12. Customer permission and public copy

Already done in Package 5: the new sentence above the button, both button labels, and the "Stop WhatsApp messages" text. Still to do: the separate offers checkbox, saving the text version, the offers opt-out, the marketing pages, and the privacy and terms text. Check the finished parts against this section and do not rebuild them.

**Booking form.** Replace the paragraph above the button and the button text:

- "By confirming, you agree that {business} can message you on WhatsApp about this booking. You can stop this any time from your booking page."
- Button: "Confirm booking". When payment is needed now: "Hold my time and pay".
- Above it, a separate checkbox, **not ticked by default**: "{business} can also send me reminders and offers on WhatsApp (optional)".

`BookingInitiateRequest` gets `offers_consent: bool = False`. Constant `CONSENT_TEXT_VERSION = "stage-1-a"`.

- When `whatsapp_consent` is true, save `booking.consent_text_version`.
- When `offers_consent` is true, set the customer's `offers_opt_in_at` and version, and clear `offers_opt_out_at`. When it is false, change nothing.
- The "stop" action on the manage page also sets `offers_opt_out_at` if the customer had opted in. Button: "Stop WhatsApp messages from {business}". Result: "{business} has been asked not to message you on WhatsApp."
- The owner booking form never sets offers consent.
- Return `offers_opted_in: bool` nowhere in Stage 1; owners do not see it yet.
- On the manage page, hide the stop button when messages are already stopped, also after a page reload. Return `whatsapp_updates_enabled` in `ManageBookingResponse`.
- Nothing sends offers in Stage 1.

**Marketing pages** (text only, no layout change):

| Place | New text |
|---|---|
| `home-content.ts`, journey "Add details" | "She enters her name and mobile number and confirms." |
| journey "WhatsApp update" → title "On WhatsApp" | "Anita taps once to send her booking to Meera Salon’s own WhatsApp number, and keeps her booking link." |
| FAQ about app or account, last sentence | "Messages go between your customers and your own WhatsApp number." |
| `app/page.tsx` feature "Booking updates on WhatsApp, sent for you." | Title "Customers message your number, not ours." Text "After booking, customers can send the details to your WhatsApp in one tap. When you confirm, move or cancel a booking, your dashboard writes the message and you send it from your own WhatsApp." |
| `mockups.tsx` `Updates()` first panel | Heading "From your WhatsApp". Bubbles: "Hi Anita, your Signature Haircut at Meera Salon is confirmed for Sat, 9 Jan, 11:30 AM." and "Hi Anita, your Signature Haircut at Meera Salon has moved to Mon, 11 Jan, 12:15 PM." |
| `mockups.tsx` consent line | "Meera Salon can message me on WhatsApp about this booking" |

**Privacy page**: replace the Messages section with: "We send account emails and booking alerts to business owners by WhatsApp and email. Businesses contact their customers from their own WhatsApp number. When you book, the form tells you that the business can message you about that booking. Reminders and offers need a separate choice, which is not ticked for you. You can stop messages from your booking page or by asking the business. If you message our number, we record event details and use a phone-derived identifier to limit replies. We do not save the text of your message." In Service providers, change the Cloudflare part to "Cloudflare for abuse prevention and image storage". In Information collected, add: "Businesses may also add photos and answers to common questions, which are public on their page."

**Terms**: replace the WhatsApp section with: "Businesses message their customers from their own WhatsApp number and are responsible for having permission, for what they send, and for respecting requests to stop. typein prepares message text but does not send it to customers. typein may contact business owners by WhatsApp and email about bookings and their account. Delivery is not guaranteed." In Customer payments, change "Where an advance is required" to "Where payment is required before a visit".

Set `lastUpdated` on both pages to your commit date and list both under "Founder must review" in the report.

**Tests:** the offers box is off by default; an unticked box does not remove an earlier choice; stopping works; version is saved.

---

## Package 13. Private links and store links

Already done in Package 5: the 7-day expiry in `_get_booking_by_token`. Still to do: the link reset, the store aliases and all text changes. Check the expiry tests cover both sides of the limit and the open-refund case.

**Private booking links**

- A link stops working 7 days after the booking's end time (merchant timezone). It stays open longer while `refund_due` or `payment_review_required` is true, or the status is PAYMENT_UNDER_REVIEW. Pass the clock into `_get_booking_by_token`. An expired link gives the same 404 as an unknown link. Apply to every `/manage/{token}` route.
- `POST /merchants/me/bookings/{id}/manage-link/reset`: under the booking lock, set `management_token_hash = NULL`, delete all `booking_management_links` for the booking, create one new link, return `{url}`. Same states as the existing link endpoint.
- Card button "Make a new link". Confirm text: "All old links for this booking will stop working. Continue?" Then copy the new link and show "New link copied. Old links no longer work."

**Store links**

- When a merchant changes its slug, save the old slug in `merchant_slug_aliases`, except `draft-…` slugs. If the merchant takes back one of its own old names, delete that alias.
- A name is unavailable if it is reserved, used by a merchant, or is another merchant's alias. Apply in `slug_available`, `signup`, `save_identity` and `update_merchant`. To avoid two people taking the same name at once, take `pg_advisory_xact_lock(hashtext('slug:' || name))` before checking and writing.
- `public_merchant()` also finds a merchant by alias, for the store, services and available times. In the storefront, when the returned `merchant.slug` differs from the address, `redirect()` to the same page under the new name. Old printed QR codes therefore keep working. The sitemap lists current names only.
- The slug still locks after the first booking.
- Settings confirm text: "Your old link and QR code will keep working. Change the address?" Help: "You can change this until your first booking. Old links keep working." Onboarding: replace "Once setup finishes, the link name is locked." with "You can change this until your first booking. Old links will keep working."

**Tests:** 6 days 23 hours works and 7 days does not; an open refund keeps it open; reset removes the original link and all others; alias redirect for the store and service pages; two merchants cannot take the same name or alias.

---

## Package 14. Data deletion command and small corrections

**Command** `backend/app/jobs/data_deletion.py`. Dry run is the default. It prints counts only, never names, phones or emails. It is never scheduled in Stage 1.

- `--lapsed`: lists slugs of merchants whose access has been locked for more than 60 days, with row counts. Read only. Use `billing_summary()` rules to decide the lock date.
- `--customer --merchant-slug X --phone Y`: removes one customer's personal details. Rows and money totals stay, because the business needs its records. Set the customer name to "Deleted customer" and the phone to `deleted-` + 8 random hex characters; clear offers fields; on their bookings clear display name, note, intake answers, payment reference, both token hashes and consent; delete their private links, message tasks and message log rows.
- `--merchant --merchant-slug X`: deletes a merchant and all its data in foreign-key order, including photo files. If `billing_payments` rows exist, keep those rows and keep the merchant row with its personal details replaced, because payment records may be required by law.
- Actual deletion needs both `--apply` and `--confirm X` where X repeats the slug. One transaction. Any error rolls everything back. In production, refuse a merchant that is not locked for more than 60 days unless `--owner-requested` is given.

**Small corrections**

- Storefront and dashboard labels instead of raw mode names. The class label "BATCH" is still visible on service cards and service pages: APPOINTMENT → "Appointment", BATCH → "Class", CUSTOM_ORDER → "Request".
- `ServicePolicyEditor`: show the rule that really applies. With a single business cutoff: "Customers can change bookings until {N} hours before." If online cancellation is off: "Customers can move but not cancel online until {N} hours before." If no single cutoff has been chosen, keep today's text.
- **Booking card wording.** Replace technical text with this. Behaviour and conditions stay the same.

| Now | New |
|---|---|
| "Service ₹X · Recorded received ₹Y" | "Total ₹X · Received ₹Y" |
| "Advance: pay at venue …" | "₹X to pay at the visit" (free booking: "Free") |
| "Advance: awaiting …" | "Waiting for payment of ₹X" |
| "Advance: claimed (receipt unverified) …" | "Customer says they paid ₹X" |
| "Advance: received …" | "₹X received" |
| "Advance: not received …" | "Payment of ₹X not received" |
| "Unverified UPI · Check your bank before confirming" | "Check your bank or UPI app before you accept this payment." |
| "Mark ₹X received offline" | "Payment received (₹X)" |
| "… · keep closed, refund due" | "Payment received (₹X). Booking stays closed, return the money" |
| "Not received - cancel" | "Payment not received" |
| "Payment needs owner verification." | remove; the box above already says it |
| "Customer-supplied reference (unverified)" | "UPI reference given by customer" |
| "Balance ₹X received offline" | "Remaining ₹X received" |
| "Refund review: advance claimed, receipt unverified." | "Did this payment arrive? If yes, return it. If not, close this." |
| "Refund due: resolve directly with the customer offline." | "Return ₹X to the customer." |
| "Mark refunded offline" | "Money returned" |
| "Verified not received" | "Payment never arrived" |
| "Advance retained per policy" | "Money kept, as per the rule the customer accepted" |
| "Stop WhatsApp updates" | "Customer does not want messages" |
| Confirm text for that button | "Stop preparing WhatsApp messages for this booking?" |

  Order on the card: details, payment status and payment buttons, message buttons, visit buttons (Reschedule, Mark attended, Mark no-show), then private link, "Customer does not want messages" and Cancel. Update the confirm dialogs in `useBookingCardActions.ts` to use the same words.
- **Other dashboard wording.** "Booking mode" → "Type". "Direct UPI advances" is covered in Package 6. "Customer change policy" → "When customers can change a booking". "Merchant-local times use X." → "Times are shown in X." In Add a booking, replace the help text with "Choose a free time. If payment is needed now, the time is held for 30 minutes." and the pending result text with "{reference}: time held for 30 minutes. Send the payment link, then check your bank before you accept the payment."
- Booking statuses in the dashboard: "Confirmed", "Attended", "No-show", "Cancelled", "Waiting for payment", "Payment to check", "Expired". Use one shared label map for the card, filter, class roster and agenda. Use the same words in sentence case on the customer manage page, with "Payment being checked" for PAYMENT_UNDER_REVIEW.

**Tests:** dry run writes nothing; wrong confirmation; another merchant's rows untouched; the same phone can book again after deletion; rollback on failure.

---

## Package 15. Documents and final check

Create `docs/stage-1-founder-setup.md` in simple English, with numbered steps and no secret values:

1. Cloudflare R2: two private buckets, `typein-media-staging` and `typein-media-production`. No public address, custom domain or DNS change. One API key per bucket with Object Read & Write, limited to that bucket. List the four storage setting names. `PUBLIC_API_URL` must be correct in each environment, because photo addresses use it.
2. Meta: the four new templates are already submitted and waiting for review: `owner_new_booking_v2`, `owner_payment_check_v1`, `owner_booking_changed_v2`, `owner_payment_reminder_v1`. Include how to check their status. Staging stays on `v1`, because the new buttons open the live dashboard. In production keep `OWNER_ALERT_TEMPLATE_SET=v1` until all four are approved, then change it to `v2`.
3. The webhook must point to the environment being tested, otherwise "VERIFY" messages do not arrive. Alerts still go to email.
4. A table of every new Railway setting: name, staging value, production value, secret yes or no, and what stops working without it. Known values: `MEDIA_S3_ENDPOINT_URL=https://c8e5d96101891db259e2937227220eb3.r2.cloudflarestorage.com`, the two bucket names, `WHATSAPP_PUBLIC_NUMBER=+918825505430`. Never write a secret value.
5. Railway scheduled service: `python -m app.jobs.owner_alerts --deliver-due`, every 10 minutes, with `OWNER_ALERT_DELIVERY_ENABLED=true`. Run `--check-config` and the dry run first.
6. Order for staging, then production: back up → apply the migration → deploy the API → check `/ready` shows `10ac00000007` → deploy the dashboard and storefront → start the scheduled service. Mention that the old API reports "not ready" between the migration and the API deploy, so do both together.
7. How to go back: redeploy the previous API, dashboard and storefront; the added columns may stay, but `/ready` of the old API expects the old revision, so explain the exact safe steps for this repo.
8. Phone test list with empty result boxes: Android and iPhone; opened from WhatsApp and from Instagram; GPay, PhonePe and Paytm; copy UPI ID, scan QR from another phone, UPI app button on and off; photo from an iPhone; alert opens the right booking after sign-in; customer message opens the owner's own WhatsApp.

Update `docs/LIVE_AUDIT_STATE.md`, `docs/MVP_PROGRESS.md`, `docs/meta-whatsapp-handoff.md` and `docs/mvp-owner-release.md` with a dated Stage 1 entry. Do not rewrite older entries. Do not claim anything was deployed or tested on a real phone.

---

## D. Prove that Stage 1 is complete

### D1. Checklist

`docs/STAGE_1_CHECKLIST.md` has one row for **every** requirement in sections C and packages 6 to 15, and one row for each main requirement of packages 1 to 5. Columns: requirement, file, test, status (`DONE` or `OPEN`). A row is DONE only when the code, the screen and an automated test exist. At the end there must be no OPEN row.

### D2. Fresh review

After the last package, start a fresh review as if someone else wrote the code. If you can use a separate review agent, use one. Read this document line by line against the final code, then check:

1. **Two people at once:** two customers take the last time; a customer pays while the owner cancels; two job runs; two photo uploads at the limit; two owners take one store name.
2. **Another business:** every new endpoint with another merchant's id returns 404 and changes nothing.
3. **Money:** NONE, ADVANCE and FULL, each with cancellation by the customer online, by the customer through the owner, and by the business, before and after the hour limit. Make one table of expected and actual results.
4. **Times:** the list shown and the booking API give the same answer for the same input, for customers and owners.
5. **Privacy:** no name, phone, email, message, code, private link or image address in logs, errors, Sentry data, job output or URLs, except the private booking link itself.
6. **Settings missing:** with every new optional setting empty, the app starts, customers can book, and owners see a clear message.
7. **Old data:** a booking, service and merchant written by the old version still open and work.
8. **No JavaScript timing problems:** forms do not accept input before they are ready.
9. **Phone screens:** 360 px and 390 px. No cut-off text, overlap or sideways scrolling.

Fix everything you find, add a test for each fix, and repeat the review until a full pass finds nothing.

### D3. Whole journeys

These run in a real browser against the disposable database, at phone and desktop width:

1. New owner: sign up → business → first service with "The full amount now" → finish → confirm email and WhatsApp number (signed fake webhook) → add photos and questions → open the store.
2. Customer books without payment → sends details to the business → the owner opens the prepared message.
3. Customer books with an advance → copies the UPI ID → "I've paid" → the owner alert is queued → a reminder is created after 30 minutes → the owner accepts → confirmation message.
4. Owner rejects the payment → the time is free again → "payment not found" message.
5. Customer moves, then cancels, before and after the refund limit → the right money text appears everywhere.
6. Owner cancels for each of the two reasons.
7. Class with a free trial seat and a full class.
8. 90-minute service, 30-minute interval, 15-minute gap.
9. Owner moves a combined-service booking while staff are hidden from customers.
10. Store name changed → old link and old service link redirect.
11. Private link reset → old links fail and the new one works.
12. Alert link → sign in → the exact booking.
13. Customer data deletion → the same phone books again.

---

## E. Final checks

Run everything on the final commit, with the tree clean. Every line must pass with no unexpected skip. If Docker or another tool is down, restart it or wait and try again; do not leave a line as "pending".

```
backend:    python -m ruff check app unit_tests alembic
            python -m pytest unit_tests/test_waitlist.py
            python -m pytest unit_tests --ignore=unit_tests/test_waitlist.py -p unit_tests.no_io_guard
            python -m scripts.check_database_free
storefront: npx next typegen, npx tsc --noEmit, npm run lint, production build
dashboard:  npx tsc -b, npm run lint, production build
root:       node e2e/prepare.cjs
            node e2e/run.cjs mocked
            node e2e/verified-local.cjs backend
            node e2e/verified-local.cjs full
            node e2e/verified-local.cjs acceptance
            node e2e/stage-1-schema-rehearsal.cjs (as set up in Package 1)
            node --test e2e/*.test.cjs scripts/*.test.cjs e2e/*.test.mjs landing/scripts/*.test.mjs
            python scripts/verify_release_gates.py
```

Then confirm by searching the final code:

- No text such as `BATCH`, `PAYMENT_UNDER_REVIEW`, "receipt unverified" or "offline refund review" is visible to owners or customers.
- No route or job can send a WhatsApp message to a customer, except a reply to someone who messaged the typein number.
- No leftover use of `dispatch_booking_message`, `notify_owner_action`, the old retain checkbox, or a hardcoded `https://app.typein.co/` alert link.
- `git diff --stat` from the base contains only files needed for Stage 1, and no generated or private file.

Take 390 px screenshots of every changed screen, look at each one, and save them in `work/stage-1-screens` with clear names. Include: store page with photos and questions, service page, booking form with each payment choice, payment screen with and without the app button, payment being checked, manage page, agenda with payments and messages, booking card in each payment state, message sheet, all Settings sections, Services with photos, Questions, onboarding steps.

---

## F. Final report

Send this only when D and E are complete. Use simple English.

```
STAGE 1 FINAL REPORT
Branch / base SHA / final SHA:
Working tree clean: yes/no
Pushed or deployed: no

RESULT
"Stage 1 code is complete" or the exact open items

CORRECTIONS 1 TO 12
Each: DONE, commit, test

PACKAGES 6 TO 15
Each: DONE, commit, what an owner or customer now sees

CHECKLIST
Total rows / DONE / OPEN

FRESH REVIEW
What was found and fixed, and the money table

DATABASE
Head revision, whether the migration file changed, rehearsal result

TESTS
Every command in section E: passed / failed / skipped
All 13 journeys: phone and desktop result

CHANGED TEST EXPECTATIONS
File | old | new | reason

DEVIATIONS
What | why | effect

SCREENSHOTS
Folder and file names

FOUNDER MUST DO TO GO LIVE
Numbered list with exact setting names, in order

FOUNDER MUST REVIEW
Privacy text, terms text, message texts

KNOWN RISKS
```

Do not write "complete" if any checklist row is OPEN or any command in section E did not pass.

---

## G. Not part of Stage 1

Quick add, next-visit reminders, plans and packages, fees, attendance registers, booking for several people, quotes, event dates, orders, trips, stays, new business types, connecting an owner's WhatsApp to the API, Instagram automation, AI replies, automatic payment confirmation, an app, staff logins, a new visual design. Do not build these.
