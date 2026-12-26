# Stage 1 checklist

The initial five rows refer to the reviewed packages at c902280. Corrections, later packages and final verification have separate rows. See the [final prompt](STAGE_1_FINAL_PROMPT.md) for exact wording and context.

| Requirement | File | Test | Status |
| --- | --- | --- | --- |
| 01-01 Stage 1 schema and settings | backend/alembic/versions | e2e/stage-1-schema-rehearsal.cjs | DONE |
| 02-01 Tenant booking detail and link after sign-in | backend/app/api/v1/operations.py | e2e/mocked/stage-1.spec.mjs | DONE |
| 03-01 Owner email and WhatsApp contact checks | backend/app/services/contact_checks.py | backend/unit_tests/test_contact_checks.py | DONE |
| 04-01 Durable owner alert queue and configured booking links | backend/app/services/owner_alerts.py | backend/tests/test_stage1_owner_alerts.py | DONE |
| 05-01 Owner-managed customer message drafts and tenant checks | backend/app/services/customer_messages.py | backend/tests/test_stage1_customer_messages.py | DONE |
| C-01 **Rule on the wrong model.** In models/entities.py, the check buffer_minutes BETWEEN 0 AND 120 was added to BatchSchedule, which has no such column. Move it to Booking. The migration is correct. Add a test that every Stage 1 check constraint sits on the right table. Also compare SQLAlchemy metadata with the migrated disposable database for all Stage 1 tables and columns, and fix real differences in type, null rule, default, index or constraint. | — | — | OPEN |
| C-02 **Alert job result.** jobs/owner_alerts.py returns exit code 1 whenever failed is above 0. An unconfirmed number, an expired alert or an already answered payment is handled normally, so Railway would show false failures. Return 1 only when a fallback email could not be sent. Report separate counts: sent, queued, emailed, resolved, email_unconfirmed, skipped, reminders_created. In --check-config also report whatsapp_configured (true or false). | — | — | OPEN |
| C-03 **Email while holding a lock.** send_fallback() keeps the alert row locked while it sends the email. Claim it in a short transaction with locked_until = now + 2 minutes, commit, send the email with the same idempotency key, then save email_sent_at and clear the lock in a second transaction. If the email fails, clear the lock so the next job run can try again. Two workers must never send twice. | — | — | OPEN |
| C-04 **Copy in the message sheet.** Without a task, "Copy message" gives no feedback, and with a task the sheet closes at once. New behaviour: copying always shows "Message copied." and keeps the sheet open; the task is marked OPENED. "Open WhatsApp" marks the task and closes the sheet, with or without a task. "Not needed" marks the task and closes it. | — | — | OPEN |
| C-05 **Sheet disappearing.** MessagesToSend returns nothing when total becomes 0, which also removes an open sheet. Keep the open MessageSheet mounted until the owner closes it. | — | — | OPEN |
| C-06 **Send again.** After "Open WhatsApp", an owner who did not press send in WhatsApp has no way back. Add last_message_kind to OwnerBooking: the newest task's kind for that booking, ignoring SUPERSEDED tasks, returned only if message_allowed is still true for it. When there is no PENDING task and last_message_kind exists, the card shows "Send message again", which opens the same sheet for that kind. Load it in the existing query, not once per row. | — | — | OPEN |
| C-07 **Sheet at the screen edge.** On a phone the dialog touches both sides. Use m-auto w-[calc(100%-2rem)] max-w-lg and limit its height to the screen, with scrolling inside. | — | — | OPEN |
| C-08 **Cancel a booking whose payment is being checked.** The API supports it but the card hides it. Show "Cancel booking" also for PAYMENT_UNDER_REVIEW, with the same three choices. | — | — | OPEN |
| C-09 **Agenda links.** Use React Router Link instead of <a href> for links inside the dashboard, so the page does not reload. "View intake answers in Bookings" must open that booking. | — | — | OPEN |
| C-10 **Phone codes.** A new phone code must make the merchant's older unused phone codes invalid, as already done for email. | — | — | OPEN |
| C-11 **Manage page.** Date and time are shown twice. Replace the Date and Time rows with one row "When": {whenText} to {end time}. Use the same format on the booking result screen. | — | — | OPEN |
| C-12 **Wrong times when an owner moves a booking.** OwnerReschedule calls the public store endpoint. That ignores the booking's own length (options and combined services), does not exclude the booking itself, and shows no times for a fixed staff member when staff are hidden from customers. Add GET /merchants/me/bookings/{booking_id}/available-slots?date= for appointments and classes, with the same calculation as the customer manage endpoint: saved duration, permitted staff, exclude this booking. The owner sees staff names. OwnerReschedule uses only this endpoint; remove the slug property from it, BookingCard and their callers when no longer used. | — | — | OPEN |
| 6-01 ManageBookingResponse and the booking result keep working for holds created before this change. | 22535c4 and QR fixture follow-up | Guarded PostgreSQL and mocked manage page | DONE |
| 6-02 upi_uri() gets an optional transaction_reference. When given, add tr = the booking reference with everything except letters and digits removed. The QR keeps the current parameters without tr. | 22535c4 and QR fixture follow-up | Database-free UPI regression | DONE |
| 6-03 payment_instructions(booking, merchant) (callers: two in confirmed_bookings.py, one in manage.py): upi_uri is set only when merchant.upi_button_enabled is true **and** booking.payment_upi_id == merchant.upi_id; otherwise null. Change the response type to allow null. Update every caller. | 22535c4 and QR fixture follow-up | Database-free UPI regression and 52 mocked cases | DONE |
| 6-04 upi_button_enabled is accepted by PATCH /merchant/me. Turning it on without a valid UPI ID: 400. Changing or clearing upi_id sets it to false automatically. | 22535c4 and QR fixture follow-up | Guarded PostgreSQL settings regression | DONE |
| 6-05 PaymentClaimRequest.transaction_reference: remove spaces, make uppercase, allow empty, else must match ^[A-Z0-9]{6,35}$. Message: "Enter the 12-digit UPI Ref No or UTR from your UPI app, or leave this empty." | 22535c4 and QR fixture follow-up | Database-free reference validation regression | DONE |
| 6-06 OwnerBooking.reference_used_before: bool: true when another booking of the same merchant has the same reference. Get this for a page of bookings with one query. | 22535c4 and QR fixture follow-up | Guarded PostgreSQL cross-tenant regression | DONE |
| 6-07 Heading: "Pay {amount} to confirm" | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-08 "Pay directly to {payee name}. Your time is held for {mm:ss}." | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-09 Read-only UPI ID with a primary button "Copy UPI ID" | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-10 Amount with a button "Copy amount" (copy 500 or 500.50, without ₹ or commas) | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-11 Only when upi_uri is present: link "Pay with UPI app". After it is tapped, always show: "Nothing opened, or the payment failed? Copy the UPI ID and pay in your UPI app." | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-12 Steps: "1. Copy the UPI ID. 2. Open GPay, PhonePe, Paytm or any UPI app and pay {amount}. 3. Come back here and tap I've paid." | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-13 <details> with summary "Paying from another phone? Scan the QR": the QR image. Show "Save QR" only when the amount is ₹2,000 or less. | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-14 Input: "UPI Ref No or UTR (optional)". Help: "It is the 12-digit number shown after you pay." | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-15 Button "I've paid" | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-16 "{business} checks the payment and then confirms your booking. typein does not collect or return this money." | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-17 Copy buttons show "UPI ID copied." or "Amount copied.". If copying fails, select the text and show "Press and hold to copy." | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-18 After "I've paid", on both the result screen and the manage page: heading "Payment sent for checking", text "{business} will check the payment and confirm your booking. Your time stays held.", and a primary link "Send payment screenshot on WhatsApp" → "Hi {business}, I paid {amount} for {service} on {when}. Name: {name}. Booking {reference}. I am sending the payment screenshot." A screenshot never confirms a booking. This replaces the current PAYMENT_UNDER_REVIEW text on the result screen and "Payment under review. Please wait…" on the manage page. After "I've paid" on the manage page, update the page without a full reload. | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-19 Keep the expired state as it is. Add business_phone, business_vertical and customer_name to ManageBookingResponse for these links. | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-20 Text: "Customers can always copy your UPI ID. This button also opens their UPI app, but some UPI apps block it for some accounts. Test it before you turn it on." | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-21 "On a phone, pay ₹1 from a different bank account." | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-22 Link "Test with ₹1" (upi://pay with the saved UPI ID, am=1.00, tn=typein test), shown only when a UPI ID is saved. | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-23 Checkbox "The ₹1 reached my account" and a button "Turn on the button", disabled until ticked. When on, show "The button is on." and "Turn off". | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 6-24 **Tests:** button hidden by default; changing the UPI ID turns it off; an old hold with the previous UPI ID has no button; tr only in the button link; reference cleaning; duplicate warning stays inside one tenant; ₹2,000 shows "Save QR" and ₹2,000.01 does not; copy failure. | 22535c4 and QR fixture follow-up | Source review and 52 mocked cases | DONE |
| 7-01 Helper effective_payment_mode(service): use the column; if NULL, work it out from the amounts as in the migration backfill. | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-02 advance_token_amount stays in step, so existing code keeps working: NONE → 0; FULL → equal to price; ADVANCE → more than 0 and not above the price. | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-03 ServiceCreate and ServiceUpdate accept payment_mode. If a request sends only advance_token_amount, derive the mode. If the price changes on a FULL service, update the amount too. FULL with price 0 is rejected: "Set a price before asking for full payment." Free demo always becomes NONE. | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-04 The check "Each variant price must cover the configured advance" applies only to ADVANCE. | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-05 resolve_appointment: NONE adds 0, ADVANCE adds that service's advance, FULL adds that service's price (the chosen variant plus its add-ons). Add these across combined services and never exceed the total. | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-06 ensure_advance_ready and the "Remove advances first" check in update_merchant apply to ADVANCE and FULL. | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-07 Return payment_mode in ServiceOut and PublicServiceOut. | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-08 Dashboard: replace the "UPI advance" field in Create a service, ServicePricingEditor and onboarding with a select "How do customers pay?": "At the visit", "A fixed advance now (UPI)", "The full amount now (UPI)". Show "Advance amount (₹)" only for the second choice. Onboarding shows the UPI ID and payee name fields for the second and third choices. | — | — | OPEN |
| 7-09  / --- / --- /  | — | — | OPEN |
| 7-10  /  REFUND_UNTIL + hours  /  The money is returned if the customer cancels more than that many hours before. After that the business may keep it. 0 hours = always returned  /  | — | — | OPEN |
| 7-11  /  KEEP  /  The business may keep it if the customer cancels. The customer can still move the booking  /  | — | — | OPEN |
| 7-12 Settings, inside "Direct UPI advances": replace the retain checkbox with two radio buttons under "If a customer cancels after paying": "Return the money if they cancel more than [hours] hours before" and "Do not return the money. They can still move the booking." Note below: "If you cancel, you must return the money or agree on a new time." | — | — | OPEN |
| 7-13 PATCH /merchant/me accepts advance_rule and advance_refund_hours. Keep retain_advance in step for older code: true when the rule is KEEP, or when hours are above 0. If only the old retain_advance is sent, map true → KEEP and false → REFUND_UNTIL with 0 hours. | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-14 On every booking with an online payment, copy the rule and hours to booking.advance_rule and booking.advance_refund_hours. Later changes by the owner do not affect old bookings. | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-15 Customer agreement: when the rule is KEEP or hours are above 0, the tick box is required and the API returns the existing POLICY_REQUIRED error without it. retention_disclosed records it. With 0 hours, show the text without a tick box. | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-16 Replace retain_advance in PublicMerchantOut, the service page and BookingForm with advance_rule and advance_refund_hours. Update every test that sends or reads the old checkbox. | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-17 In customer_messages.refund_text, change the KEEP text to: "As per the rule you accepted, the payment is not returned." | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-18 can_retain(booking) takes the merchant timezone. Keep all existing conditions, and add: rule is KEEP (or NULL with retention_disclosed), or the rule is REFUND_UNTIL and the time between cancelled_at and the start is not more than the agreed hours. Update every caller. cancelled_by_customer is now also true for "The customer asked to cancel". | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 7-19 Dashboard card: rename "No refund due (retained per policy)" to "Keep the money (customer accepted this rule)". | — | — | OPEN |
| 7-20 Text shown before payment, on the service page and the manage page: | — | — | OPEN |
| 7-21 KEEP: "If you cancel, {business} keeps the {amount} you paid. You can still move your booking until {cutoff} hours before." | — | — | OPEN |
| 7-22 Above 0 hours: "If you cancel more than {N} hours before, {business} returns the {amount} you paid. After that, the business may keep it." | — | — | OPEN |
| 7-23 0 hours: "If you cancel, {business} returns the {amount} you paid." | — | — | OPEN |
| 7-24 Always add: "If {business} cancels, your money is returned." | — | — | OPEN |
| 7-25 Tick box: "I understand and agree." | — | — | OPEN |
| 7-26 Leave out "until {cutoff} hours before" if the merchant has no single cutoff. If online cancellation is off, add "To cancel, message the business." | — | — | OPEN |
| 7-27 **Tests:** all modes with variants, add-ons and combined services; old requests without payment_mode; both rules on each side of the hour limit; exactly at the limit; business cancellation can never be retained; settings changes do not affect old bookings. | 5367973 | 428 guarded unit and 56 PostgreSQL cases | DONE |
| 8-01 Created only by the job in Package 4, for bookings with status PAYMENT_UNDER_REVIEW and advance status CLAIMED: | 658733c | 59 guarded PostgreSQL cases with synthetic providers | DONE |
| 8-02 First reminder: at least 30 minutes after payment_claimed_at. | 658733c | 59 guarded PostgreSQL cases with synthetic providers | DONE |
| 8-03 Second and last reminder: at least 3 hours after payment_claimed_at **and** at least 2 hours 30 minutes after the first reminder was created. | 658733c | 59 guarded PostgreSQL cases with synthetic providers | DONE |
| 8-04 No reminders from 9:00 PM to 8:00 AM in the merchant's timezone. They become due after 8:00 AM. | 658733c | 59 guarded PostgreSQL cases with synthetic providers | DONE |
| 8-05 Skip bookings that have already started. | 658733c | 59 guarded PostgreSQL cases with synthetic providers | DONE |
| 8-06 Check the status again when creating and again just before sending. If the owner has already answered, do not send; set failed with error_code="resolved" and send no email. | 658733c | 59 guarded PostgreSQL cases with synthetic providers | DONE |
| 8-07 If a retry of a reminder falls between 9:00 PM and 8:00 AM, move next_attempt_at to 8:00 AM. Other alerts are sent at any hour. | 658733c | 59 guarded PostgreSQL cases with synthetic providers | DONE |
| 8-08 Use the two dedupe keys, so two job runs at once cannot create the same reminder twice. | 658733c | 59 guarded PostgreSQL cases with synthetic providers | DONE |
| 8-09 Never cancel, confirm or release a booking automatically. | 658733c | 59 guarded PostgreSQL cases with synthetic providers | DONE |
| 8-10 Agenda: put payments waiting for a check at the very top. Heading "Payments to check ({total})", each row showing customer, amount, service, when and time since the claim, linking to the booking. This replaces the current single amber link. | 658733c and eeb4d20 | Agenda checks in 52 mocked cases | DONE |
| 8-11 **Tests:** 29 and 30 minutes, 3 hours, night hours, a claim at 10 PM, payment answered between creation and sending, never a third reminder. | 658733c | 59 guarded PostgreSQL cases with synthetic providers | DONE |
| 9-01  / --- / --- / --- /  | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-02  /  Show start times every  /  slot_interval_minutes  /  15, 30, 60 minutes  /  | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-03  /  Customers must book at least  /  min_notice_minutes  /  No limit (0), 1 hour, 2 hours, 4 hours, 12 hours, 1 day, 2 days before  /  | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-04  /  Gap after each appointment  /  buffer_minutes  /  None, 5, 10, 15, 20, 30, 45, 60 minutes  /  | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-05  /  Customers can book up to  /  booking_window_days  /  14, 30, 60, 90, 180, 365, followed by the words "days ahead" as separate text  /  | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-06 Help: "When you add a booking yourself, only the gap applies. Class times come from your class timetable." | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-07 Add booking_rules(merchant), which reads the four values safely with defaults 30, 60, 0, 90. | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-08 **Interval:** start times run from each opening time in steps of the interval, not in steps of the service length. The full service must fit before closing. Change the loop in appointment_availability and pass the interval to on_slot_grid in appointment_values and move_booking. | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-09 **Gap:** saved on the booking as buffer_minutes for APPOINTMENT bookings, at creation. Two appointments clash when existing.start < new.end + new.gap **and** existing.end + existing.gap > new.start. The gap may run past closing time. It applies between appointments only; class checks (teacher_reserved, teacher_is_free) are unchanged. Change both has_overlap and the lists inside appointment_availability. In SQL, compare minutes, for example extract(epoch from end_time)/60 + buffer_minutes. Do not add an interval to a time column; it wraps at midnight. payments/reconciliation.py keeps working with a default gap of 0. | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-10 When a booking moves, it keeps its own saved gap. | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-11 **Minimum notice:** only for customers, only for APPOINTMENT. Apply it in the list of times, at booking and when a customer moves a booking. Error 409 TOO_SOON: "That time is too soon. Please choose a later time." | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-12 **How far ahead:** only for customers, all modes. Later dates return no times. Booking or moving there gives 409 TOO_FAR: "Bookings are open only up to {date}. Please choose an earlier date." | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-13 Bookings and moves made by the owner skip notice and how-far-ahead, but never skip overlap, gap, closures or staff hours. Give appointment_availability and move_booking an explicit customer: bool argument. The owner's slot endpoints (/merchants/me/available-slots and the new one from correction 12) pass false. Pass it through service_availability and get_availability too. | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-14 The owner may still choose any future time that is on the interval grid and free. | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-15 Return min_notice_minutes and booking_window_days in the public merchant. Set the max date on the booking form, class timetable and manage page. | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-16 Existing bookings stay valid when settings change. | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-17 **Required test example:** open 10:00–20:00, 90-minute service, 30-minute interval → 18 start times, first 10:00, last 18:30. With a 15-minute gap and a booking 10:00–11:30 that has that gap, the next free start is 12:00. With another booking at 14:00, 12:00 is free and 12:30 is not. | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 9-18 When a customer opens the form and today has no times left, show: "No times left on this date. Please choose another date." Existing saved test data must set the interval it expects instead of depending on the service length. | fc22cad | Guarded backend, frontend builds and 52 mocked cases | DONE |
| 10-01 Add boto3 and Pillow to requirements.txt, pinned to the current stable versions that support Python 3.13. | — | — | OPEN |
| 10-02 New file services/media.py. Storage is any S3-compatible service; the founder will use Cloudflare R2. **The buckets are private.** The typein API shows the photos itself, so no storage domain, DNS change or public bucket is needed. Run storage calls and image work in a thread so they do not block the server. | — | — | OPEN |
| 10-03 Accept JPEG, PNG and WebP. Maximum 10 MB: read at most 10 MB + 1 byte. Trust the decoded format, not the file name or content type. | — | — | OPEN |
| 10-04 Reject images above 40 million pixels, animated images, and anything Pillow cannot fully open. | — | — | OPEN |
| 10-05 Correct the rotation from EXIF, convert to RGB (transparent areas become white), then save as WebP **without EXIF or location data**: large = longest side 1600 px, quality 82; small = longest side 480 px, quality 78. Never enlarge. | — | — | OPEN |
| 10-06 Keys: m/{merchant_id}/{random uuid}-large.webp and -small.webp. Headers: image/webp and public, max-age=31536000, immutable. | — | — | OPEN |
| 10-07 Image address saved in the database: {media base}/{merchant_id}/{random uuid}-large.webp (and -small.webp), where media base is media_public_base_url, or {public_api_url}/api/v1/media when that setting is empty. | — | — | OPEN |
| 10-08 Save to storage first, then the database. If the database fails, delete the new files. When replacing or deleting, remove old files only after commit; failure to remove is logged without details and does not fail the request. | — | — | OPEN |
| 10-09 Any of the four storage settings (endpoint, bucket, access key id, secret access key) missing → 503 MEDIA_UNAVAILABLE "Photo upload is not ready yet. You can use an image link for now." Everything else keeps working. | — | — | OPEN |
| 10-10 merchant_id must be a UUID, and file_name must match ^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}-(large / small)\.webp$. Anything else: 404. Build the storage key only from these checked parts, so no other object in the bucket can ever be read. | — | — | OPEN |
| 10-11 Read the object from private storage in a thread and return it. Never redirect to storage or reveal its address. | — | — | OPEN |
| 10-12 Headers: Content-Type: image/webp, Cache-Control: public, max-age=31536000, immutable, ETag, X-Content-Type-Options: nosniff, Cross-Origin-Resource-Policy: cross-origin. Return 304 when If-None-Match matches. | — | — | OPEN |
| 10-13 Missing object: 404 with Cache-Control: no-store. Storage error or missing settings: 503 with Cache-Control: no-store. Set a storage timeout of 5 seconds. | — | — | OPEN |
| 10-14 Photos stay visible when the owner's subscription is locked, like the rest of the store. | — | — | OPEN |
| 10-15 POST /merchants/me/media: multipart file, purpose (LOGO, COVER, SERVICE), service_id for SERVICE. | — | — | OPEN |
| 10-16 LOGO and COVER: one each. A new one replaces the old one and sets merchant.logo_url or cover_image_url to the large URL. | — | — | OPEN |
| 10-17 SERVICE: up to 4 per service. A fifth: 409 PHOTO_LIMIT "You can add up to 4 photos. Remove one first." | — | — | OPEN |
| 10-18 DELETE /merchants/me/media/{id}: for LOGO and COVER, also clear the merchant field if it still points to that image. | — | — | OPEN |
| 10-19 GET /merchants/me/media: list, with service_id. | — | — | OPEN |
| 10-20 PUT /merchants/me/services/{service_id}/photos/order: list of ids; the first photo is the main one. | — | — | OPEN |
| 10-21 Errors: 400 INVALID_IMAGE "Choose a JPG, PNG or WebP photo under 10 MB." Limit uploads to 60 per hour per merchant. | — | — | OPEN |
| 10-22 Settings section "Logo and cover". Keep the two URL fields under <details> with summary "Use an image link instead", with their own button "Save image links". saveProfile must no longer send logo_url or cover_image_url; otherwise an old form value would overwrite a newly uploaded photo. When an owner saves a different link, remove the uploaded photo it replaces, after commit. | — | — | OPEN |
| 10-23 Each service: section "Photos ({n} of 4)", with "Make main photo" and "Remove". Help: "Use your own work. Ask the customer before you use a photo that shows them." | — | — | OPEN |
| 10-24 The founder must be able to test on staging: a wrong or missing key must show the 503 message, never a crash. Add python -m app.jobs.check_media --check-config (reports only which settings are present) and --round-trip (writes, reads and deletes one small test object, refused unless --confirm-bucket repeats the bucket name). It prints PASS or FAIL and no secret. | — | — | OPEN |
| 10-25 **Tests:** the public photo address with a good key, a bad name, a path trick such as ../, a missing photo, 304 and storage failure; fake storage only; wrong type with a correct name; broken file; size limits; EXIF and GPS removed; rotation; limit of 4 under two requests at once; another tenant; missing settings; files cleaned up when the database fails; saving the profile after an upload keeps the new logo and cover. | — | — | OPEN |
| 11-01 GET /merchants/me/faqs → list. PUT /merchants/me/faqs → replaces the whole list in one transaction. Maximum 12. Question 3–120 characters, answer 2–500. Trim, reject blank and duplicate questions (ignoring case). Fields: question, answer, is_active; the order in the list is the display order. | — | — | OPEN |
| 11-02 Add faqs: [{question, answer}] (active only) to StorefrontResponse. | — | — | OPEN |
| 11-03 Storefront: section "Common questions" after the services and timetable and before BusinessDetails. Use <details> and <summary>. Plain text only, keep line breaks. Hide the section when empty. Also show it on the service page, below the booking form. | — | — | OPEN |
| 11-04 Dashboard: new page /dashboard/questions, menu label "Questions", using the question-mark circle icon from the existing lucide-react package (CircleQuestionMark, or CircleHelp if that is the exported name). Heading "Common questions". Text: "Answers show on your store. You can also copy one to reply in WhatsApp or Instagram." Each row: question, answer, "Show on store" checkbox, "Move up", "Move down", "Remove", "Copy reply". Buttons "Add question" and "Save". Warn before leaving with unsaved changes. | — | — | OPEN |
| 11-05 "Copy reply" copies the answer, a blank line, then Book here: {store link}. | — | — | OPEN |
| 11-06 "Suggested questions": tapping one adds the question with an empty answer. Never invent an answer. Hide questions already in the list. | — | — | OPEN |
| 11-07 Suggested for everyone: "Where are you, and is there parking?", "How early should I come?", "How do I pay?", "Can I change or cancel my booking?" | — | — | OPEN |
| 11-08  / --- / --- /  | — | — | OPEN |
| 11-09  /  SALON  /  "Do you serve women, men and children?", "Is the price different for long hair?", "Which products do you use?"  /  | — | — | OPEN |
| 11-10  /  NAIL_STUDIO  /  "Do you remove old gel or extensions?", "Can I bring a design photo?", "Is nail art extra?"  /  | — | — | OPEN |
| 11-11  /  BRIDAL_STUDIO  /  "Do you offer a trial?", "Do you come to the venue?", "Are hairstyling and draping included?", "How early should I book for a wedding?"  /  | — | — | OPEN |
| 11-12  /  YOGA_DANCE  /  "Can beginners join?", "Can I try one class first?", "What should I wear or bring?", "Which age groups can join?"  /  | — | — | OPEN |
| 11-13  /  BEAUTY_CLINIC  /  "Do I need a consultation first?", "Who will I see at my visit?", "How should I prepare for my visit?"  /  | — | — | OPEN |
| 11-14  /  HEALTH_WELLNESS  /  "Do I need to bring reports?", "Who will I see at my visit?", "How long is a visit?"  /  | — | — | OPEN |
| 11-15 **Tests:** limits, order, hidden questions, HTML shown as plain text, another tenant, copy text. | — | — | OPEN |
| 12-01 Already done in Package 5: the new sentence above the button, both button labels, and the "Stop WhatsApp messages" text. Still to do: the separate offers checkbox, saving the text version, the offers opt-out, the marketing pages, and the privacy and terms text. Check the finished parts against this section and do not rebuild them. | — | — | OPEN |
| 12-02 "By confirming, you agree that {business} can message you on WhatsApp about this booking. You can stop this any time from your booking page." | — | — | OPEN |
| 12-03 Button: "Confirm booking". When payment is needed now: "Hold my time and pay". | — | — | OPEN |
| 12-04 Above it, a separate checkbox, **not ticked by default**: "{business} can also send me reminders and offers on WhatsApp (optional)". | — | — | OPEN |
| 12-05 When whatsapp_consent is true, save booking.consent_text_version. | — | — | OPEN |
| 12-06 When offers_consent is true, set the customer's offers_opt_in_at and version, and clear offers_opt_out_at. When it is false, change nothing. | — | — | OPEN |
| 12-07 The "stop" action on the manage page also sets offers_opt_out_at if the customer had opted in. Button: "Stop WhatsApp messages from {business}". Result: "{business} has been asked not to message you on WhatsApp." | — | — | OPEN |
| 12-08 The owner booking form never sets offers consent. | — | — | OPEN |
| 12-09 Return offers_opted_in: bool nowhere in Stage 1; owners do not see it yet. | — | — | OPEN |
| 12-10 On the manage page, hide the stop button when messages are already stopped, also after a page reload. Return whatsapp_updates_enabled in ManageBookingResponse. | — | — | OPEN |
| 12-11 Nothing sends offers in Stage 1. | — | — | OPEN |
| 12-12  / --- / --- /  | — | — | OPEN |
| 12-13  /  home-content.ts, journey "Add details"  /  "She enters her name and mobile number and confirms."  /  | — | — | OPEN |
| 12-14  /  journey "WhatsApp update" → title "On WhatsApp"  /  "Anita taps once to send her booking to Meera Salon’s own WhatsApp number, and keeps her booking link."  /  | — | — | OPEN |
| 12-15  /  FAQ about app or account, last sentence  /  "Messages go between your customers and your own WhatsApp number."  /  | — | — | OPEN |
| 12-16  /  app/page.tsx feature "Booking updates on WhatsApp, sent for you."  /  Title "Customers message your number, not ours." Text "After booking, customers can send the details to your WhatsApp in one tap. When you confirm, move or cancel a booking, your dashboard writes the message and you send it from your own WhatsApp."  /  | — | — | OPEN |
| 12-17  /  mockups.tsx Updates() first panel  /  Heading "From your WhatsApp". Bubbles: "Hi Anita, your Signature Haircut at Meera Salon is confirmed for Sat, 9 Jan, 11:30 AM." and "Hi Anita, your Signature Haircut at Meera Salon has moved to Mon, 11 Jan, 12:15 PM."  /  | — | — | OPEN |
| 12-18  /  mockups.tsx consent line  /  "Meera Salon can message me on WhatsApp about this booking"  /  | — | — | OPEN |
| 12-19 Set lastUpdated on both pages to your commit date and list both under "Founder must review" in the report. | — | — | OPEN |
| 12-20 **Tests:** the offers box is off by default; an unticked box does not remove an earlier choice; stopping works; version is saved. | — | — | OPEN |
| 13-01 Already done in Package 5: the 7-day expiry in _get_booking_by_token. Still to do: the link reset, the store aliases and all text changes. Check the expiry tests cover both sides of the limit and the open-refund case. | — | — | OPEN |
| 13-02 A link stops working 7 days after the booking's end time (merchant timezone). It stays open longer while refund_due or payment_review_required is true, or the status is PAYMENT_UNDER_REVIEW. Pass the clock into _get_booking_by_token. An expired link gives the same 404 as an unknown link. Apply to every /manage/{token} route. | — | — | OPEN |
| 13-03 POST /merchants/me/bookings/{id}/manage-link/reset: under the booking lock, set management_token_hash = NULL, delete all booking_management_links for the booking, create one new link, return {url}. Same states as the existing link endpoint. | — | — | OPEN |
| 13-04 Card button "Make a new link". Confirm text: "All old links for this booking will stop working. Continue?" Then copy the new link and show "New link copied. Old links no longer work." | — | — | OPEN |
| 13-05 When a merchant changes its slug, save the old slug in merchant_slug_aliases, except draft-… slugs. If the merchant takes back one of its own old names, delete that alias. | — | — | OPEN |
| 13-06 A name is unavailable if it is reserved, used by a merchant, or is another merchant's alias. Apply in slug_available, signup, save_identity and update_merchant. To avoid two people taking the same name at once, take pg_advisory_xact_lock(hashtext('slug:'  /  /  name)) before checking and writing. | — | — | OPEN |
| 13-07 public_merchant() also finds a merchant by alias, for the store, services and available times. In the storefront, when the returned merchant.slug differs from the address, redirect() to the same page under the new name. Old printed QR codes therefore keep working. The sitemap lists current names only. | — | — | OPEN |
| 13-08 The slug still locks after the first booking. | — | — | OPEN |
| 13-09 Settings confirm text: "Your old link and QR code will keep working. Change the address?" Help: "You can change this until your first booking. Old links keep working." Onboarding: replace "Once setup finishes, the link name is locked." with "You can change this until your first booking. Old links will keep working." | — | — | OPEN |
| 13-10 **Tests:** 6 days 23 hours works and 7 days does not; an open refund keeps it open; reset removes the original link and all others; alias redirect for the store and service pages; two merchants cannot take the same name or alias. | — | — | OPEN |
| 14-01 --lapsed: lists slugs of merchants whose access has been locked for more than 60 days, with row counts. Read only. Use billing_summary() rules to decide the lock date. | — | — | OPEN |
| 14-02 --customer --merchant-slug X --phone Y: removes one customer's personal details. Rows and money totals stay, because the business needs its records. Set the customer name to "Deleted customer" and the phone to deleted- + 8 random hex characters; clear offers fields; on their bookings clear display name, note, intake answers, payment reference, both token hashes and consent; delete their private links, message tasks and message log rows. | — | — | OPEN |
| 14-03 --merchant --merchant-slug X: deletes a merchant and all its data in foreign-key order, including photo files. If billing_payments rows exist, keep those rows and keep the merchant row with its personal details replaced, because payment records may be required by law. | — | — | OPEN |
| 14-04 Actual deletion needs both --apply and --confirm X where X repeats the slug. One transaction. Any error rolls everything back. In production, refuse a merchant that is not locked for more than 60 days unless --owner-requested is given. | — | — | OPEN |
| 14-05 Storefront and dashboard labels instead of raw mode names. The class label "BATCH" is still visible on service cards and service pages: APPOINTMENT → "Appointment", BATCH → "Class", CUSTOM_ORDER → "Request". | — | — | OPEN |
| 14-06 ServicePolicyEditor: show the rule that really applies. With a single business cutoff: "Customers can change bookings until {N} hours before." If online cancellation is off: "Customers can move but not cancel online until {N} hours before." If no single cutoff has been chosen, keep today's text. | — | — | OPEN |
| 14-07 **Booking card wording.** Replace technical text with this. Behaviour and conditions stay the same. | — | — | OPEN |
| 14-08  / --- / --- /  | — | — | OPEN |
| 14-09  /  "Service ₹X · Recorded received ₹Y"  /  "Total ₹X · Received ₹Y"  /  | — | — | OPEN |
| 14-10  /  "Advance: pay at venue …"  /  "₹X to pay at the visit" (free booking: "Free")  /  | — | — | OPEN |
| 14-11  /  "Advance: awaiting …"  /  "Waiting for payment of ₹X"  /  | — | — | OPEN |
| 14-12  /  "Advance: claimed (receipt unverified) …"  /  "Customer says they paid ₹X"  /  | — | — | OPEN |
| 14-13  /  "Advance: received …"  /  "₹X received"  /  | — | — | OPEN |
| 14-14  /  "Advance: not received …"  /  "Payment of ₹X not received"  /  | — | — | OPEN |
| 14-15  /  "Unverified UPI · Check your bank before confirming"  /  "Check your bank or UPI app before you accept this payment."  /  | — | — | OPEN |
| 14-16  /  "Mark ₹X received offline"  /  "Payment received (₹X)"  /  | — | — | OPEN |
| 14-17  /  "… · keep closed, refund due"  /  "Payment received (₹X). Booking stays closed, return the money"  /  | — | — | OPEN |
| 14-18  /  "Not received - cancel"  /  "Payment not received"  /  | — | — | OPEN |
| 14-19  /  "Payment needs owner verification."  /  remove; the box above already says it  /  | — | — | OPEN |
| 14-20  /  "Customer-supplied reference (unverified)"  /  "UPI reference given by customer"  /  | — | — | OPEN |
| 14-21  /  "Balance ₹X received offline"  /  "Remaining ₹X received"  /  | — | — | OPEN |
| 14-22  /  "Refund review: advance claimed, receipt unverified."  /  "Did this payment arrive? If yes, return it. If not, close this."  /  | — | — | OPEN |
| 14-23  /  "Refund due: resolve directly with the customer offline."  /  "Return ₹X to the customer."  /  | — | — | OPEN |
| 14-24  /  "Mark refunded offline"  /  "Money returned"  /  | — | — | OPEN |
| 14-25  /  "Verified not received"  /  "Payment never arrived"  /  | — | — | OPEN |
| 14-26  /  "Advance retained per policy"  /  "Money kept, as per the rule the customer accepted"  /  | — | — | OPEN |
| 14-27  /  "Stop WhatsApp updates"  /  "Customer does not want messages"  /  | — | — | OPEN |
| 14-28  /  Confirm text for that button  /  "Stop preparing WhatsApp messages for this booking?"  /  | — | — | OPEN |
| 14-29 **Other dashboard wording.** "Booking mode" → "Type". "Direct UPI advances" is covered in Package 6. "Customer change policy" → "When customers can change a booking". "Merchant-local times use X." → "Times are shown in X." In Add a booking, replace the help text with "Choose a free time. If payment is needed now, the time is held for 30 minutes." and the pending result text with "{reference}: time held for 30 minutes. Send the payment link, then check your bank before you accept the payment." | — | — | OPEN |
| 14-30 Booking statuses in the dashboard: "Confirmed", "Attended", "No-show", "Cancelled", "Waiting for payment", "Payment to check", "Expired". Use one shared label map for the card, filter, class roster and agenda. Use the same words in sentence case on the customer manage page, with "Payment being checked" for PAYMENT_UNDER_REVIEW. | — | — | OPEN |
| 14-31 **Tests:** dry run writes nothing; wrong confirmation; another merchant's rows untouched; the same phone can book again after deletion; rollback on failure. | — | — | OPEN |
| 15-01 Cloudflare R2: two private buckets, typein-media-staging and typein-media-production. No public address, custom domain or DNS change. One API key per bucket with Object Read & Write, limited to that bucket. List the four storage setting names. PUBLIC_API_URL must be correct in each environment, because photo addresses use it. | — | — | OPEN |
| 15-02 Meta: the four new templates are already submitted and waiting for review: owner_new_booking_v2, owner_payment_check_v1, owner_booking_changed_v2, owner_payment_reminder_v1. Include how to check their status. Staging stays on v1, because the new buttons open the live dashboard. In production keep OWNER_ALERT_TEMPLATE_SET=v1 until all four are approved, then change it to v2. | — | — | OPEN |
| 15-03 The webhook must point to the environment being tested, otherwise "VERIFY" messages do not arrive. Alerts still go to email. | — | — | OPEN |
| 15-04 A table of every new Railway setting: name, staging value, production value, secret yes or no, and what stops working without it. Known values: MEDIA_S3_ENDPOINT_URL=https://c8e5d96101891db259e2937227220eb3.r2.cloudflarestorage.com, the two bucket names, WHATSAPP_PUBLIC_NUMBER=+918825505430. Never write a secret value. | — | — | OPEN |
| 15-05 Railway scheduled service: python -m app.jobs.owner_alerts --deliver-due, every 10 minutes, with OWNER_ALERT_DELIVERY_ENABLED=true. Run --check-config and the dry run first. | — | — | OPEN |
| 15-06 Order for staging, then production: back up → apply the migration → deploy the API → check /ready shows 10ac00000007 → deploy the dashboard and storefront → start the scheduled service. Mention that the old API reports "not ready" between the migration and the API deploy, so do both together. | — | — | OPEN |
| 15-07 How to go back: redeploy the previous API, dashboard and storefront; the added columns may stay, but /ready of the old API expects the old revision, so explain the exact safe steps for this repo. | — | — | OPEN |
| 15-08 Phone test list with empty result boxes: Android and iPhone; opened from WhatsApp and from Instagram; GPay, PhonePe and Paytm; copy UPI ID, scan QR from another phone, UPI app button on and off; photo from an iPhone; alert opens the right booking after sign-in; customer message opens the owner's own WhatsApp. | — | — | OPEN |
| 15-09 Update docs/LIVE_AUDIT_STATE.md, docs/MVP_PROGRESS.md, docs/meta-whatsapp-handoff.md and docs/mvp-owner-release.md with a dated Stage 1 entry. Do not rewrite older entries. Do not claim anything was deployed or tested on a real phone. | — | — | OPEN |
| D-01 After the last package, start a fresh review as if someone else wrote the code. If you can use a separate review agent, use one. Read this document line by line against the final code, then check: | — | — | OPEN |
| D-02 **Two people at once:** two customers take the last time; a customer pays while the owner cancels; two job runs; two photo uploads at the limit; two owners take one store name. | — | — | OPEN |
| D-03 **Another business:** every new endpoint with another merchant's id returns 404 and changes nothing. | — | — | OPEN |
| D-04 **Money:** NONE, ADVANCE and FULL, each with cancellation by the customer online, by the customer through the owner, and by the business, before and after the hour limit. Make one table of expected and actual results. | — | — | OPEN |
| D-05 **Times:** the list shown and the booking API give the same answer for the same input, for customers and owners. | — | — | OPEN |
| D-06 **Privacy:** no name, phone, email, message, code, private link or image address in logs, errors, Sentry data, job output or URLs, except the private booking link itself. | — | — | OPEN |
| D-07 **Settings missing:** with every new optional setting empty, the app starts, customers can book, and owners see a clear message. | — | — | OPEN |
| D-08 **Old data:** a booking, service and merchant written by the old version still open and work. | — | — | OPEN |
| D-09 **No JavaScript timing problems:** forms do not accept input before they are ready. | — | — | OPEN |
| D-10 **Phone screens:** 360 px and 390 px. No cut-off text, overlap or sideways scrolling. | — | — | OPEN |
| D-11 New owner: sign up → business → first service with "The full amount now" → finish → confirm email and WhatsApp number (signed fake webhook) → add photos and questions → open the store. | — | — | OPEN |
| D-12 Customer books without payment → sends details to the business → the owner opens the prepared message. | — | — | OPEN |
| D-13 Customer books with an advance → copies the UPI ID → "I've paid" → the owner alert is queued → a reminder is created after 30 minutes → the owner accepts → confirmation message. | — | — | OPEN |
| D-14 Owner rejects the payment → the time is free again → "payment not found" message. | — | — | OPEN |
| D-15 Customer moves, then cancels, before and after the refund limit → the right money text appears everywhere. | — | — | OPEN |
| D-16 Owner cancels for each of the two reasons. | — | — | OPEN |
| D-17 Class with a free trial seat and a full class. | — | — | OPEN |
| D-18 90-minute service, 30-minute interval, 15-minute gap. | — | — | OPEN |
| D-19 Owner moves a combined-service booking while staff are hidden from customers. | — | — | OPEN |
| D-20 Store name changed → old link and old service link redirect. | — | — | OPEN |
| D-21 Private link reset → old links fail and the new one works. | — | — | OPEN |
| D-22 Alert link → sign in → the exact booking. | — | — | OPEN |
| D-23 Customer data deletion → the same phone books again. | — | — | OPEN |
| E-01 backend:    python -m ruff check app unit_tests alembic | — | — | OPEN |
| E-02 python -m pytest unit_tests/test_waitlist.py | — | — | OPEN |
| E-03 python -m pytest unit_tests --ignore=unit_tests/test_waitlist.py -p unit_tests.no_io_guard | — | — | OPEN |
| E-04 python -m scripts.check_database_free | — | — | OPEN |
| E-05 storefront: npx next typegen, npx tsc --noEmit, npm run lint, production build | — | — | OPEN |
| E-06 dashboard:  npx tsc -b, npm run lint, production build | — | — | OPEN |
| E-07 root:       node e2e/prepare.cjs | — | — | OPEN |
| E-08 node e2e/run.cjs mocked | — | — | OPEN |
| E-09 node e2e/verified-local.cjs backend | — | — | OPEN |
| E-10 node e2e/verified-local.cjs full | — | — | OPEN |
| E-11 node e2e/verified-local.cjs acceptance | — | — | OPEN |
| E-12 node e2e/stage-1-schema-rehearsal.cjs (as set up in Package 1) | — | — | OPEN |
| E-13 node --test e2e/*.test.cjs scripts/*.test.cjs e2e/*.test.mjs landing/scripts/*.test.mjs | — | — | OPEN |
| E-14 python scripts/verify_release_gates.py | — | — | OPEN |
| E-15 No text such as BATCH, PAYMENT_UNDER_REVIEW, "receipt unverified" or "offline refund review" is visible to owners or customers. | — | — | OPEN |
| E-16 No route or job can send a WhatsApp message to a customer, except a reply to someone who messaged the typein number. | — | — | OPEN |
| E-17 No leftover use of dispatch_booking_message, notify_owner_action, the old retain checkbox, or a hardcoded https://app.typein.co/ alert link. | — | — | OPEN |
| E-18 git diff --stat from the base contains only files needed for Stage 1, and no generated or private file. | — | — | OPEN |
