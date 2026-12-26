# typein Stage 1: complete implementation instructions for Codex

You are implementing Stage 1 of typein. Every product decision has already been made and is written here. Your job is execution. Do not redesign, rename, add features, or improve copy. Use the exact text, fields, endpoints and rules below.

**Stage 1 goal**

1. Customers talk to the business on the business's own WhatsApp number. The typein number is used only to alert owners.
2. UPI payment works for every customer by copying the UPI ID. The app button appears only after the owner has tested it.
3. Owner alerts are not lost, and each opens the exact booking.
4. Owners can upload photos, answer common questions, choose how customers pay, and control booking times.
5. Private links, old store links, owner contact details and data deletion are handled safely.

---

## A. Rules for the whole task

### A1. Working copy

- Main repo: `C:\Github_folder\take-india`. Base branch: `codex/ops-readiness` (live commit `613231d1c6c0c7c2a81accad0bf779c5a845a5b1`). If that branch has newer commits, use its latest commit and report the SHA.
- Do not use `codex/railway-migration`, `typein-v1-pilot-fixes` or `typein-v1-mvp`. They are older.
- Create a separate worktree so the live copy is untouched:
  `git -C C:\Github_folder\take-india worktree add C:\Users\vinayachandran\Documents\Codex\typein-stage-1 -b codex/stage-1 codex/ops-readiness`
- If `codex/stage-1` already exists, continue on it. Do not recreate or reset it.
- Save this file as `docs/STAGE_1_CODEX_PROMPT.md` in the new worktree and commit it first. The local test tools refuse to run with uncommitted files.
- Python used by the team: `C:\Github_folder\take-india\backend\.venv\Scripts\python.exe`. Install new Python packages with `pip install --target work/python-deps` inside the new worktree, because the test scripts already read that folder. Use `npm ci` in `dashboard`, `storefront` and `e2e`.

### A2. Preflight, before any product change

1. Confirm the branch, the base SHA and a clean tree.
2. Confirm `python -m alembic heads` shows only `10ac00000006`.
3. Read `backend/app/core/runtime_readiness.py`, `scripts/verify_release_gates.py`, `e2e/local-target.cjs`, `e2e/standing-local.cjs`, `docs/LIVE_AUDIT_STATE.md` and `storefront/AGENTS.md`.
4. Run the full test list in section Q on the untouched base and write down the results. Later you must show which failures existed before you started.

### A3. How to work

- Do the packages in order, 1 to 15. One commit per package: `stage-1(NN): short title`. Tests belong in the same commit.
- **No creative decisions.** For any screen, reuse the nearest existing component and the existing classes:
  - Dashboard: `panel`, `primary`, `secondary`, `icon-button`, `tag`, `chip`, plain `<label>` inputs. Notice box: `rounded-xl bg-[#fff8e9] p-4 text-sm text-[#614819]`. Warning box: `rounded-xl bg-amber-100 p-3 text-amber-950`. Error: `rounded-xl bg-red-50 p-4 text-red-700` with `role="alert"`. Success or status text: `<p role="status">`.
  - Storefront: the card, button and input class strings already used in `booking-form.tsx`, `payment-panel.tsx` and `manage-client.tsx`.
  - No new colours, fonts, icon sets, animations, UI libraries or state libraries.
- Every new control must work at 360 px width, by keyboard, with a visible label, and must be at least 44 px tall when it is a main action.
- If this document conflicts with the code, choose the smallest change that delivers the described behaviour, and record it under "Deviations". Stop and ask only if you would otherwise lose data, break security, or need a secret.
- Keep tenant safety: every owner query filters by `merchant.id`. Keep the existing lock order: merchant row, then booking, then customer.
- Match each file's existing line endings (most source files use CRLF; `docs/migrations/pilot_*.sql` uses LF).
- `backend/app/phase2_main.py` and the old Razorpay booking flow are out of scope. Keep them importable; do not extend them.
- `landing/` is a separate waitlist site. Do not change it.
- Never weaken, skip or delete a test to make it pass. Update a test only when this document changes the behaviour it checks.

### A4. Not allowed

- No push, merge, deploy, or change in Railway, Vercel, Neon, Meta, Cloudflare or Razorpay.
- No migration against staging, production or any shared database. Only the disposable local container made by the existing scripts.
- No real WhatsApp message, email or payment.
- Never open, print or commit `.env` files or secret values.
- Do not change `POLICY`, `POLICY_HASH`, `CANDIDATE` or `PROTECTED` in `e2e/standing-local.cjs`. The founder authorises changing only the schema revision strings and `FULL_SCHEMA_HASH`, because this stage adds one migration.

### A5. If you run low on context

Finish the current package, run its tests, commit, and give the report in section R with the next package number. The founder will reply "Continue Stage 1 from package N". Re-read this file at that point.

---

## B. Shared formats

Create `backend/app/services/display.py` with these functions and use them everywhere below. Do not use `%-d` or `%#d`; they behave differently on Windows and Linux.

| Function | Output |
|---|---|
| `when_text(day, start)` | `Sat, 9 Jan, 4:00 PM` |
| `rupee_text(amount)` | `₹1,500`, or `₹1,500.50` when there are paise. Indian digit grouping: `₹1,50,000` |
| `first_name(name)` | First word of the name, max 40 characters |
| `one_line(value, limit=200)` | `" ".join(str(value).split())[:limit]` |
| `wa_link(phone, text)` | `https://wa.me/<digits only>?text=<URL-encoded text>` |
| `service_words(merchant, title)` | `visit` when `business_vertical` is `BEAUTY_CLINIC` or `HEALTH_WELLNESS`; otherwise the service title exactly as saved |

Add the same `whenText` and `waLink` helpers to `storefront/src/lib/whatsapp.ts`, and `whenText` to `dashboard/src/lib/time.ts`. Replace raw dates such as `2027-01-09` on the booking result screen, manage page and dashboard booking card with `whenText`.

---

## Package 1. Database migration and settings

One migration for the whole stage: `backend/alembic/versions/10ac00000007_stage_1.py`, `revision = "10ac00000007"`, `down_revision = "10ac00000006"`. Write it in the style of `10ac00000006`. If a later package needs a schema correction, edit this same file, because it has not been applied anywhere shared.

The previous app version must be able to read and write normally after this migration. So all new columns are nullable or have a server default.

**`merchants`**

| Column | Type and rule |
|---|---|
| `upi_button_enabled` | boolean NOT NULL DEFAULT false |
| `advance_rule` | varchar(16) NULL, CHECK in (`REFUND_UNTIL`,`KEEP`) |
| `advance_refund_hours` | integer NOT NULL DEFAULT 0, CHECK 0 to 720 |
| `slot_interval_minutes` | integer NOT NULL DEFAULT 30, CHECK in (15,30,60) |
| `min_notice_minutes` | integer NOT NULL DEFAULT 60, CHECK 0 to 10080 |
| `buffer_minutes` | integer NOT NULL DEFAULT 0, CHECK 0 to 120 |
| `booking_window_days` | integer NOT NULL DEFAULT 90, CHECK 1 to 365 |
| `email_verified_at` | timestamptz NULL |
| `alert_phone_verified` | varchar(24) NULL (the exact number that was verified) |

Backfill `advance_rule`: `KEEP` when `retain_advance` is true, otherwise `REFUND_UNTIL`.

**`services`**: `payment_mode` varchar(8) NULL, CHECK in (`NONE`,`ADVANCE`,`FULL`). Backfill: advance 0 → `NONE`; advance > 0 and equal to price → `FULL`; otherwise `ADVANCE`.

**`bookings`**: `buffer_minutes` integer NOT NULL DEFAULT 0, CHECK 0 to 120; `advance_rule` varchar(16) NULL; `advance_refund_hours` integer NULL; `cancelled_at` timestamptz NULL; `consent_text_version` varchar(16) NULL. Backfill `advance_rule = 'KEEP'` where `retention_disclosed`.

**`customers`**: `offers_opt_in_at` timestamptz NULL; `offers_opt_in_version` varchar(16) NULL; `offers_opt_out_at` timestamptz NULL.

**`message_log`**: add `kind` varchar(32) NULL; `dedupe_key` varchar(160) NULL UNIQUE; `payload` JSONB NULL; `next_attempt_at` timestamptz NULL; `locked_until` timestamptz NULL; `email_sent_at` timestamptz NULL. Replace the attempts check with 0 to 5 (its real database name is `ck_message_log_ck_message_log_message_log_attempts`). Add a partial index on `next_attempt_at` where `status='queued' AND kind IS NOT NULL`.

**New tables**. All have `merchant_id` NOT NULL with a foreign key to `merchants(id)` ON DELETE CASCADE. Tenant-pair foreign keys follow the existing `(id, merchant_id)` pattern.

| Table | Columns |
|---|---|
| `customer_message_tasks` | `id` uuid PK; `merchant_id`; `booking_id` uuid (pair FK to bookings, ON DELETE CASCADE); `kind` varchar(32) NOT NULL; `status` varchar(16) NOT NULL DEFAULT 'PENDING', CHECK in (PENDING, OPENED, DISMISSED, SUPERSEDED); `created_at`; `closed_at` NULL. Partial unique index on `booking_id` where `status='PENDING'`. Index on `(merchant_id, status, created_at)` |
| `media_assets` | `id` uuid PK; `merchant_id`; `service_id` uuid NULL (pair FK to services, ON DELETE CASCADE); `purpose` varchar(8) CHECK in (LOGO, COVER, SERVICE); `object_key` varchar(200) NOT NULL UNIQUE; `thumb_key` varchar(200) NOT NULL UNIQUE; `url` varchar(500) NOT NULL; `thumb_url` varchar(500) NOT NULL; `width`, `height` integer NOT NULL; `sort_order` integer NOT NULL DEFAULT 0; `created_at`. CHECK: `(purpose = 'SERVICE') = (service_id IS NOT NULL)` |
| `merchant_faqs` | `id` uuid PK; `merchant_id`; `question` varchar(120) NOT NULL; `answer` varchar(500) NOT NULL; `is_active` boolean NOT NULL DEFAULT true; `sort_order` integer NOT NULL. Index on `(merchant_id, sort_order)` |
| `merchant_slug_aliases` | `slug` varchar(120) PK; `merchant_id`; `created_at` |
| `contact_checks` | `id` uuid PK; `merchant_id`; `channel` varchar(8) CHECK in (EMAIL, PHONE); `target` varchar(320) NOT NULL; `token_hash` varchar(64) NOT NULL UNIQUE; `expires_at` NOT NULL; `used_at` NULL; `created_at` NOT NULL |

Add matching SQLAlchemy models and export them in `app/models/__init__.py`.

**Downgrade:** raise an exception (same pattern as `10ac00000006`) if any new table has rows, any `message_log.attempts > 3`, any merchant uses a non-default new setting, or any customer has an offers opt-in. Otherwise drop everything added and restore the old attempts check.

Write new constraint names explicitly in the raw SQL so the downgrade can drop them by name.

**Settings in `core/config.py`:**

```python
owner_alert_template_set: Literal["v1", "v2"] = "v1"
owner_alert_delivery_enabled: bool = False
whatsapp_owner_new_booking_button_template: str = "owner_new_booking_v2"
whatsapp_owner_booking_changed_button_template: str = "owner_booking_changed_v2"
whatsapp_owner_payment_check_template: str = "owner_payment_check_v1"
whatsapp_owner_payment_reminder_template: str = "owner_payment_reminder_v1"
whatsapp_public_number: str | None = None
media_s3_endpoint_url: str | None = None
media_s3_bucket: str | None = None
media_s3_access_key_id: SecretStr | None = None
media_s3_secret_access_key: SecretStr | None = None
media_public_base_url: str | None = None
```

`media_public_base_url` is optional. When empty, use `{public_api_url}/api/v1/media`. None of these settings is added to `REQUIRED_SETTINGS`. The app must start without them.

**Keep the release tools aligned:**

- `10ac00000006` → `10ac00000007` where it means "current head": `runtime_readiness.py`, `e2e/local-target.cjs`, `e2e/standing-local.cjs`, `e2e/standing-local.test.cjs`, `e2e/target.test.cjs`, `scripts/seed_pilot_sandbox.py`, `unit_tests/test_subscription_billing.py`, `unit_tests/test_v1_booking_model.py`, `unit_tests/test_waitlist.py`. Leave historical references alone, including `test_final_input_policies.py`, `final_inputs_*.sql` and dated records in docs.
- Regenerate `docs/migrations/pilot_upgrade.sql`, `pilot_downgrade.sql` and `pilot_disposable_full_schema.sql` using the same Alembic commands and `guarded_sql()` as `verify_release_gates.py`. Then update only `FULL_SCHEMA_HASH` to the new SHA-256.
- In `verify_release_gates.py`, add the four new template names to `approved` and rename the label to "ten approved template defaults".
- Add `MEDIA_S3_ACCESS_KEY_ID` and `MEDIA_S3_SECRET_ACCESS_KEY` to the forbidden secret-name lists in both `check_release.cjs` files, with one test each.

**Tests:** single head; upgrade and guarded downgrade in the disposable database; backfills for all payment modes and both advance rules.

---

## Package 2. One page for one booking

1. `GET /api/v1/merchants/me/bookings/{booking_id}` in `operations.py`, returning `OwnerBooking`. Use `owner_booking_query(merchant.id)` plus the id. Missing or another tenant's booking: 404 `NOT_FOUND`. Send `Cache-Control: no-store`.
2. Move the booking card out of `BookingsPage.tsx` into `dashboard/src/components/BookingCard.tsx`, together with its actions. Behaviour stays the same. `BookingsPage` and the new page both use it.
3. New page `dashboard/src/pages/BookingPage.tsx` at `/dashboard/bookings/:bookingId`. Content: link "← All bookings", heading "Booking", the card, and the usual loading and error states. For 404 show: "This booking was not found in this account."
4. In `ProtectedRoute.tsx`, pass `location.pathname + location.search` as `from`, so an alert link still opens after sign-in. `AuthPage` already accepts only paths starting with `/dashboard`; keep that check.
5. `AgendaBooking` also returns the booking `id`. In the agenda, make the service title and "Unverified UPI" links open `/dashboard/bookings/{id}`.
6. Cancel on the card: replace the single confirm dialog. Tapping "Cancel booking" shows this inline inside the card:
   - Text: "Who is cancelling?"
   - Button "The customer asked to cancel" → `reason: "CUSTOMER_REQUEST"`
   - Button "We need to cancel" → `reason: "BUSINESS"`
   - Button "Keep booking" → closes the choice
7. `POST /merchants/me/bookings/{id}/cancel` accepts an optional body `{ "reason": "BUSINESS" | "CUSTOMER_REQUEST" }`, default `BUSINESS`. For `CUSTOMER_REQUEST` set `cancelled_by_customer = True`.
8. `change_policy.cancel_booking()` gets a keyword `now` and sets `booking.cancelled_at` whenever a booking becomes cancelled. Update every caller.

**Tests:** another tenant gets 404; the link survives login; both cancel reasons; `cancelled_at` is set in every cancel path.

---

## Package 3. Check the owner's email and alert number

**The effective alert number** is `owner_alert_phone or phone_number`. It counts as verified only when `merchant.alert_phone_verified` equals it exactly. So changing either number automatically makes it unverified.

Add to `MerchantOut`: `email_verified: bool`, `alert_phone: str`, `alert_phone_verified: bool`.

**Backend**, new file `api/v1/contact_checks.py`, router prefix `/merchants/me/contact-check`, registered in `v1_main.py` in both the router list and the `require_billing_access` group:

- `POST /email`: invalidate older unused EMAIL checks, create a token with `opaque_token()` and store `token_hash()`, expiry 24 hours, target = `merchant.email`. Email it in the background. Return `{"message": "Check your email for the link."}`. Limit: 5 per hour per merchant, using the existing limiter.
- `POST /phone`: 503 `VERIFY_UNAVAILABLE` "WhatsApp verification is not available right now." when `whatsapp_public_number` is empty. Otherwise create a 6-character code from `ABCDEFGHJKLMNPQRSTUVWXYZ23456789`, store only `token_hash("phone:" + code)`, expiry 15 minutes, target = effective alert number. Return `{ "code", "whatsapp_url", "expires_at" }`, where the URL is `wa_link(whatsapp_public_number, "VERIFY " + code)`. If a hash collides, generate another code. Same limit.
- `POST /api/v1/auth/verify-email` (public, in `auth_sessions.py`, origin check and rate limit like `reset-password`): body `{ "token" }`. Valid and unused, and the merchant's email still equals the target → set `email_verified_at` and `used_at`. Otherwise 400 `VERIFY_INVALID` "This link is invalid or expired. Request another one from Settings."

Email subject: "Confirm your email for typein". Text: "Confirm this email address to get booking alerts from typein: {url} This link works once and expires in 24 hours. If you did not create a typein account, ignore this email." URL: `{dashboard_origin()}/verify-email#token={raw}`.

**Webhook** (`whatsapp_webhooks.py`): after the existing `eligible()` check passes, and before a generic redirect is reserved, look at text messages only. If `message["text"]["body"]` matches `^\s*VERIFY\s+([A-Za-z0-9]{6})\s*$`:

- Find an unused, unexpired PHONE check by hash whose `target` digits equal the sender's digits. If found: set `used_at`, set `merchant.alert_phone_verified = target`, but only if the target is still the effective alert number. Reply: "Done. This number will now get booking alerts for {business_name}."
- Not found: reply "That code did not work. Open Settings in typein and get a new code."
- Never save or log the text, code or phone. Do not also send the generic redirect. Limit failed replies to 5 per hour per sender hash.

**Dashboard:**

- Public route `/verify-email`, built like `PasswordRecoveryPage` in reset mode (read the token from the hash, then clear the hash). Button "Confirm email". Success: "Email confirmed." with a link "Open dashboard".
- New component `ContactChecks.tsx`, first section in Settings, `id="alerts"`, heading "Where you get booking alerts":
  - Row "Email · {email}": tag "Confirmed" or button "Send confirmation link".
  - Row "WhatsApp · {alert_phone}": tag "Confirmed" or button "Confirm on WhatsApp". After tapping, show: "Send this message from {alert_phone}. Code: {code}. It works for 15 minutes.", an `<a>` "Open WhatsApp", and a button "I sent it" that reloads the merchant.
  - Help text: "Until your WhatsApp number is confirmed, alerts go to your email."
- Agenda notice when the number is not verified: "Booking alerts are going to your email. Confirm your WhatsApp number to get them on WhatsApp." with link "Confirm now" to `/dashboard/settings#alerts`.
- Settings labels: "Phone" → "Business WhatsApp number (customers message this number)". "Private WhatsApp for owner alerts (optional)" → "Different WhatsApp number for your alerts (optional)". Onboarding: "Customer-facing phone" → "Business WhatsApp number (customers message this number)".

**Tests:** wrong sender, expired, reused and mistyped codes; a changed phone number becomes unverified; duplicate webhook; message text never stored or logged; email token single use.

---

## Package 4. Owner alerts that are not lost

New file `backend/app/services/owner_alerts.py`. It replaces `dispatch_booking_message`. After all callers have moved, delete `dispatch_booking_message` and update its tests. Keep the customer template settings and the `send_booking_*` functions unchanged; Stage 4 uses them, but nothing may call them now.

**Creating an alert**: `add_owner_alert(db, merchant, booking, kind, dedupe_key, values, now) -> UUID | None`

- Adds a `MessageLog` row **in the same transaction as the booking change**: `status="queued"`, `attempts=0`, `next_attempt_at=now`, `recipient` = effective alert number, `template_name` = the template for the current set.
- Uses `INSERT ... ON CONFLICT (dedupe_key) DO NOTHING RETURNING id`.
- All values pass through `one_line()`; Meta rejects line breaks in variables.
- After commit, the route adds `background_tasks.add_task(deliver_owner_alert, alert_id)`.

| Kind | When | Dedupe key |
|---|---|---|
| `OWNER_NEW_BOOKING` | A customer's online booking is confirmed | `new:{booking_id}` |
| `OWNER_PAYMENT_CHECK` | A customer taps "I've paid" | `claim:{booking_id}` |
| `OWNER_CANCELLED` | A customer cancels online | `cancel:{booking_id}` |
| `OWNER_MOVED` | A customer moves the booking online | `move:{booking_id}:{now.isoformat()}` |
| `OWNER_PAYMENT_REMINDER` | Package 8 | `remind1:{booking_id}`, `remind2:{booking_id}` |

No alert for actions the owner did, and none for an unpaid hold.

**Values and templates.** `booking_url` = `{public_dashboard_url}/dashboard/bookings/{booking_id}`. This removes all three hardcoded `https://app.typein.co/` strings. With `v2`, send a URL button component: `{"type":"button","sub_type":"url","index":"0","parameters":[{"type":"text","text": str(booking_id)}]}`. Extend `_send_template` with an optional button value.

| Kind | v1 template and values | v2 template and body values |
|---|---|---|
| New booking | `owner_new_booking_v1`: customer, service, when, payment, booking_url | `owner_new_booking_v2`: customer, service, when, payment |
| Payment check | `owner_new_booking_v1`: customer, service, when, "Says they paid {amount}. Please check", booking_url | `owner_payment_check_v1`: customer, amount, service, when |
| Cancelled | `owner_booking_changed_v1`: customer, service, "Cancelled by customer", booking_url | `owner_booking_changed_v2`: customer, service, "Cancelled by customer" |
| Moved | same, "Moved to {when}" | same, "Moved to {when}" |
| Reminder | `owner_booking_changed_v1`: customer, service, "Payment is waiting for your check", booking_url | `owner_payment_reminder_v1`: customer, amount, service |

The `payment` value: "Free trial" when `is_demo` or the total is 0; otherwise "{total}, pay at visit".

**Sending**: `deliver_owner_alert(alert_id)`

1. Claim in one short transaction: `UPDATE ... SET locked_until = now + 2 minutes, attempts = attempts + 1 WHERE id = :id AND status='queued' AND attempts < 5 AND next_attempt_at <= now AND (locked_until IS NULL OR locked_until < now) RETURNING ...`. No row means someone else has it; stop.
2. If older than 12 hours: `status="failed"`, `error_code="expired"`.
3. If the effective alert number is not verified: `status="failed"`, `error_code="unverified"`. No WhatsApp call.
4. Otherwise call Meta **outside** the transaction. Accepted → `status="sent"` and save the provider id. Retryable → stay `queued` and set `next_attempt_at` to 1, 5, 30 or 120 minutes after attempts 1, 2, 3 and 4. Attempt 5 or a permanent error → `failed`.
5. On any final state set `payload = NULL`.
6. On `failed` with `email_sent_at` NULL: send one email, then set `email_sent_at`. Idempotency key `owner-alert/{alert_id}`.
7. No exception may reach the customer or undo the booking. Never log names, phones, payloads or exception text.

A rare duplicate alert after a crash is acceptable. A lost alert is not.

Fallback email, with no customer details. Subject: "typein: {label}". Labels: "New booking", "Payment to check", "Booking cancelled by customer", "Booking moved by customer", "Payment still waiting for you". Text: "{label} at {business_name}. Open the booking: {booking_url}".

**Job**: `backend/app/jobs/owner_alerts.py`, copying the safety pattern of `jobs/trial_reminders.py`: dry run by default, `--check-config`, `--deliver-due`, JSON counts only, exit codes 0, 1 and 2. `--deliver-due` is refused unless `OWNER_ALERT_DELIVERY_ENABLED=true`. Each run:

1. Creates the payment reminders from Package 8.
2. Sends up to 100 due alerts, picked with `FOR UPDATE SKIP LOCKED`, oldest first.
3. Sends the fallback email for alerts that Meta later reported as `failed` through the webhook (`kind IS NOT NULL`, `email_sent_at IS NULL`, less than 24 hours old).
4. Clears `payload` from any alert older than 7 days.

Do not add a loop inside the web process.

**Exact template text for the setup document** (language `en`, category Utility; button type "Visit website", dynamic URL `https://app.typein.co/dashboard/bookings/{{1}}`):

| Name | Body | Button |
|---|---|---|
| `owner_new_booking_v2` | `New booking. {{1}} booked {{2}} for {{3}}. Payment: {{4}}. Open the booking to see the details.` | `Open booking` |
| `owner_payment_check_v1` | `Please check a payment. {{1}} says they paid {{2}} for {{3}} on {{4}}. Check your bank or UPI app, then open the booking to accept or reject it.` | `Check payment` |
| `owner_booking_changed_v2` | `Booking update. {{1}}, {{2}}: {{3}}. Open the booking to see the details.` | `Open booking` |
| `owner_payment_reminder_v1` | `Reminder: a payment is waiting for you. {{1}} says they paid {{2}} for {{3}}. Their time stays held until you answer. Open the booking to accept or reject it.` | `Check payment` |

**Tests:** the alert row rolls back with the booking; two workers cannot both claim one alert; the retry times; the 12-hour limit; unverified number sends email only; one email only; late webhook failure; v1 and v2 payload shapes; the log contains no personal data.

---

## Package 5. Customer messages go through the owner's WhatsApp

**Stop all customer messages from the typein number.** Remove the customer sends in `enqueue_confirmation`, `cancel_managed_booking`, `reschedule_managed_booking` and `notify_owner_action`. Rename what remains so the names stay truthful.

### 5a. Message tasks

New file `backend/app/services/customer_messages.py`.

`add_message_task(db, booking, kind, now)` runs in the same transaction as the change. It does nothing if `whatsapp_consent_at` is NULL. It first marks the booking's PENDING task `SUPERSEDED`, then adds the new one.

| Kind | Created when |
|---|---|
| `CONFIRMED` | An online booking is confirmed without payment; a manual booking is confirmed; the owner marks a waiting payment as received |
| `MOVED` | The owner moves a booking |
| `CANCELLED_BY_BUSINESS` | The owner cancels with reason BUSINESS; a schedule exception cancels it |
| `CANCELLED_AS_ASKED` | The owner cancels with reason CUSTOMER_REQUEST |
| `PAYMENT_NOT_RECEIVED` | The owner marks an open payment as not received |

When the customer cancels or moves online, when attendance is marked, or when consent is stopped, mark the PENDING task `SUPERSEDED` and create nothing.

Two more kinds are on demand only, with no task: `REMINDER` and `PAYMENT_LINK`.

### 5b. Exact message text

`{link}` is a new private booking link. `{store}` is the public store link. `{first}`, `{service}` and `{when}` come from section B. Join the main text and the last line with one blank line. If a line does not apply, leave it out.

| Kind | Text |
|---|---|
| `CONFIRMED` | `Hi {first}, your {service} at {business} is confirmed for {when}. {money}` then `View or change your booking: {link}` |
| `MOVED` | `Hi {first}, your {service} at {business} has moved to {when}.` then `View or change your booking: {link}` |
| `CANCELLED_BY_BUSINESS` | `Hi {first}, sorry, we had to cancel your {service} at {business} on {when}. {refund}` then `Book another time: {store}` |
| `CANCELLED_AS_ASKED` | `Hi {first}, your {service} at {business} on {when} is cancelled, as you asked. {refund}` then `Book another time: {store}` |
| `PAYMENT_NOT_RECEIVED` | `Hi {first}, we could not find your payment of {amount} for your {service} at {business} on {when}, so the booking is not confirmed. If you paid, please reply with a screenshot.` then `Book again: {store}` |
| `REMINDER` | `Hi {first}, a reminder: your {service} at {business} is on {when}.` then `Directions: {maps_url}` (only if set) then `View or change your booking: {link}` |
| `PAYMENT_LINK` | `Hi {first}, your {service} at {business} on {when} is held for you until {hold time}. Please pay {amount} to confirm it: {link}` |

`{money}`: free trial → "It is a free trial."; paid part → "We received {paid}. {balance} is left to pay at your visit."; fully paid → "We received your full payment of {paid}."; nothing paid → "You can pay {total} at your visit."; total 0 → nothing.

`{refund}`: only when `refund_due`. Received payment and the business may keep it (`can_retain`) → "As per the rule you accepted, the advance is not returned."; received otherwise → "We will return your {paid}."; claimed → "We will check your payment and return it if we received it."

### 5c. Endpoints (in `operations.py`, prefix `/merchants/me`)

- `GET /message-tasks?limit=20` → `{ items, total }`, newest first. Each item: `id, booking_id, kind, customer_name, service_title, when, created_at`. Only PENDING tasks. For `CONFIRMED` and `MOVED`, only bookings that have not started. For the others, only tasks from the last 48 hours.
- `POST /bookings/{booking_id}/message-preview`, body `{ "kind" }` → `{ kind, text, whatsapp_url, customer_phone, task_id }`. `task_id` is the booking's PENDING task of the same kind, else null. When the text needs `{link}`, create one `BookingManagementLink`. `Cache-Control: no-store`. Never log the text or link.
  - Allowed states: `CONFIRMED`, `MOVED`, `REMINDER` need status CONFIRMED and a start in the future; `PAYMENT_LINK` needs an active hold; the cancelled kinds need CANCELLED; `PAYMENT_NOT_RECEIVED` needs advance status NOT_RECEIVED. Otherwise 409 `INVALID_STATE` "This message does not match the booking any more."
  - No consent: 409 `NO_CONSENT` "This customer has not agreed to WhatsApp messages. You can call them instead."
- `POST /message-tasks/{task_id}/status`, body `{ "status": "OPENED" | "DISMISSED" }`. Safe to repeat.

### 5d. Dashboard

- `MessageSheet.tsx`: a native `<dialog>` with classes `panel m-auto w-full max-w-lg`. Heading "Message {customer name}". It loads the preview, then shows the text in a read-only box, then:
  - a real link styled `primary`: `<a href={whatsapp_url} target="_blank" rel="noopener noreferrer">Open WhatsApp</a>`. On click, set the task to OPENED without blocking the link. Do not use `window.open` or `location.assign` after waiting for a request; phones block that.
  - "Copy message" (also sets OPENED)
  - "Not needed" (sets DISMISSED; only when there is a task)
  - "Close"
  - Small text: "This opens your own WhatsApp. Check the message and tap send. Use the WhatsApp account of your business number."
- `MessagesToSend.tsx` on the Agenda page, above today's bookings, shown only when `total > 0`. Heading "Messages to send ({total})". Row: customer name, service, when, and a button "Send". Row labels: "Booking confirmed", "Booking moved", "Booking cancelled", "Booking cancelled", "Payment not found".
- Never show "Sent" or "Delivered" for these messages. After opening, the row disappears.
- `BookingCard`: a pending task shows a "Send message" button. A confirmed future booking also shows "Send reminder". An active hold shows "Send payment link". Each opens `MessageSheet`.
- `PrivateLink.tsx`: remove "Share on WhatsApp", because it sent a bare link. Keep "Copy private link".
- `ManualBooking.tsx`: after saving with consent, show "Send confirmation on WhatsApp" for a confirmed booking or "Send payment link" for a hold. Change the consent label to: "The customer agreed that we can message them on WhatsApp about this booking."

### 5e. Storefront result screen

Pass `businessPhone` and `businessVertical` to `BookingForm`. For a CONFIRMED booking, replace the text about WhatsApp updates with, in this order:

1. Primary link: "Send details to {business} on WhatsApp" → `waLink(businessPhone, "Hi {business}, I booked {service} for {when}. Name: {name}. Booking {reference}.")`
2. "View or change this booking"
3. Button "Copy my booking link". After copying: "Link copied. Save it to change your booking later."
4. The existing calendar link
5. Text: "Save your booking link. {business} can message you on WhatsApp if anything changes."

Never put the private link inside the message to the business. If the business phone is missing, hide item 1. For clinics, use "a visit" instead of the service name.

Update `redirect_reply.TEXT` to: "This number only sends booking alerts to business owners. To talk to a business, open its booking page and tap WhatsApp."

**Tests:** no code path sends a customer message through Meta; one PENDING task per booking; superseding; every text above; clinics never show a treatment name; no consent; another tenant; the link expires as in Package 13; the page works when the WhatsApp link is opened on a phone-size screen.

---

## Package 6. Payment screen that works on every phone

**Why:** NPCI limits on app-to-app UPI payments to personal and unverified accounts can make the "Pay with UPI app" button fail even when the UPI ID is correct. Copying the UPI ID must therefore be the main way. The button is an extra.

**Backend**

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

After "I've paid", on both the result screen and the manage page: heading "Payment sent for checking", text "{business} will check the payment and confirm your booking. Your time stays held.", and a primary link "Send payment screenshot on WhatsApp" → "Hi {business}, I paid {amount} for {service} on {when}. Name: {name}. Booking {reference}. I am sending the payment screenshot." A screenshot never confirms a booking.

Keep the expired state as it is. Add `business_phone`, `business_vertical` and `customer_name` to `ManageBookingResponse` for these links.

**Dashboard `UpiSettings.tsx`**, new block "Pay with UPI app button":

- Text: "Customers can always copy your UPI ID. This button also opens their UPI app, but some UPI apps block it for some accounts. Test it before you turn it on."
- "On a phone, pay ₹1 from a different bank account."
- Link "Test with ₹1" (`upi://pay` with the saved UPI ID, `am=1.00`, `tn=typein test`), shown only when a UPI ID is saved.
- Checkbox "The ₹1 reached my account" and a button "Turn on the button", disabled until ticked. When on, show "The button is on." and "Turn off".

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

Storefront service page, below the price: "Pay at your visit", "Pay {advance} now, the rest at your visit", or "Pay the full amount now to confirm". The home page text of a store: "Choose a service to see free times. If payment is needed now, your time is held for 15 minutes while you pay the business directly."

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

Created only by the job in Package 4, for bookings with status PAYMENT_UNDER_REVIEW and advance status CLAIMED:

- First reminder: at least 30 minutes after `payment_claimed_at`.
- Second and last reminder: at least 3 hours after `payment_claimed_at` **and** at least 2 hours 30 minutes after the first reminder was created.
- No reminders from 9:00 PM to 8:00 AM in the merchant's timezone. They become due after 8:00 AM.
- Skip bookings that have already started.
- Check the status again when creating and again just before sending. If the owner has already answered, do not send; set `failed` with `error_code="resolved"` and send no email.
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
- Bookings and moves made by the owner skip notice and how-far-ahead, but never skip overlap, gap, closures or staff hours. Give `appointment_availability` and `move_booking` an explicit `customer: bool` argument. The owner's slot endpoint passes false.
- Return `min_notice_minutes` and `booking_window_days` in the public merchant. Set the `max` date on the booking form, class timetable and manage page.
- Existing bookings stay valid when settings change.

**Required test example:** open 10:00–20:00, 90-minute service, 30-minute interval → 18 start times, first 10:00, last 18:30. With a 15-minute gap and a booking 10:00–11:30 that has that gap, the next free start is 12:00. With another booking at 14:00, 12:00 is free and 12:30 is not.

Also test: split hours, combined services, two staff, hidden staff, an unpaid hold, today's notice across midnight, timezone, owner and customer differences, and that the list and the booking API always agree.

---

## Package 10. Photo upload

Add `boto3` and `Pillow` to `requirements.txt`, pinned to the current stable versions that support Python 3.13.

New file `services/media.py`. Storage is any S3-compatible service; the founder will use Cloudflare R2. **The buckets are private.** The typein API shows the photos itself, so no storage domain, DNS change or public bucket is needed. Run storage calls and image work in a thread so they do not block the server.

- Accept JPEG, PNG and WebP. Maximum 10 MB: read at most 10 MB + 1 byte. Trust the decoded format, not the file name or content type.
- Reject images above 40 million pixels, animated images, and anything Pillow cannot fully open.
- Correct the rotation from EXIF, convert to RGB (transparent areas become white), then save as WebP **without EXIF or location data**: large = longest side 1600 px, quality 82; small = longest side 480 px, quality 78. Never enlarge.
- Keys: `m/{merchant_id}/{random uuid}-large.webp` and `-small.webp`. Headers: `image/webp` and `public, max-age=31536000, immutable`.
- Image address saved in the database: `{media base}/{merchant_id}/{random uuid}-large.webp` (and `-small.webp`), where media base is described in Package 1.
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

- Settings section "Logo and cover". Keep the two URL fields under `<details>` with summary "Use an image link instead".
- Each service: section "Photos ({n} of 4)", with "Make main photo" and "Remove". Help: "Use your own work. Ask the customer before you use a photo that shows them."

**Storefront:** the service card shows the main photo (small version) above the title, full card width, `aspect-[4/3] object-cover rounded-2xl`, lazy loading. The service page shows the main photo large, with the others in a horizontal scroll row; tapping one makes it the large photo. Alt text: "{service title}, photo {n}". No photos → today's layout. Use `next/image` with `unoptimized`, like existing images. Reject non-HTTPS URLs with `publicImage()`.

**Tests:** the public photo address with a good key, a bad name, a path trick such as `../`, a missing photo, 304 and storage failure; fake storage only; wrong type with a correct name; broken file; size limits; EXIF and GPS removed; rotation; limit of 4 under two requests at once; another tenant; missing settings; files cleaned up when the database fails.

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

**Booking form.** Replace the paragraph above the button and the button text:

- "By confirming, you agree that {business} can message you on WhatsApp about this booking. You can stop this any time from your booking page."
- Button: "Confirm booking". When payment is needed now: "Hold my time and pay".
- Above it, a separate checkbox, **not ticked by default**: "{business} can also send me reminders and offers on WhatsApp (optional)".

`BookingInitiateRequest` gets `offers_consent: bool = False`. Constant `CONSENT_TEXT_VERSION = "stage-1-a"`.

- When `whatsapp_consent` is true, save `booking.consent_text_version`.
- When `offers_consent` is true, set the customer's `offers_opt_in_at` and version, and clear `offers_opt_out_at`. When it is false, change nothing.
- The "stop" action on the manage page also sets `offers_opt_out_at` if the customer had opted in. Button: "Stop WhatsApp messages from {business}". Result: "{business} has been asked not to message you on WhatsApp."
- The owner booking form never sets offers consent.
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

**Private booking links**

- A link stops working 7 days after the booking's end time (merchant timezone). It stays open longer while `refund_due` or `payment_review_required` is true, or the status is PAYMENT_UNDER_REVIEW. Pass the clock into `_get_booking_by_token`. An expired link gives the same 404 as an unknown link. Apply to every `/manage/{token}` route.
- `POST /merchants/me/bookings/{id}/manage-link/reset`: under the booking lock, set `management_token_hash = NULL`, delete all `booking_management_links` for the booking, create one new link, return `{url}`. Same states as the existing link endpoint.
- Card button "Make a new link". Confirm text: "All old links for this booking will stop working. Continue?" Then copy the new link and show "New link copied. Old links no longer work."

**Store links**

- When a merchant changes its slug, save the old slug in `merchant_slug_aliases`, except `draft-…` slugs. If the merchant takes back one of its own old names, delete that alias.
- A name is unavailable if it is reserved, used by a merchant, or is another merchant's alias. Apply in `slug_available`, `signup`, `save_identity` and `update_merchant`. To avoid two people taking the same name at once, take `pg_advisory_xact_lock(hashtext('slug:' || name))` before checking and writing.
- `public_merchant()` also finds a merchant by alias. In the storefront, when the returned `merchant.slug` differs from the address, `redirect()` to the same page under the new name. Old printed QR codes therefore keep working. The sitemap lists current names only.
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

- Storefront labels instead of raw mode names: APPOINTMENT → "Appointment", BATCH → "Class", CUSTOM_ORDER → "Request".
- `ServicePolicyEditor`: show the rule that really applies. With a single business cutoff: "Customers can change bookings until {N} hours before." If online cancellation is off: "Customers can move but not cancel online until {N} hours before." If no single cutoff has been chosen, keep today's text.
- Booking statuses in the dashboard: "Confirmed", "Attended", "No-show", "Cancelled", "Waiting for payment", "Payment to check", "Expired".

**Tests:** dry run writes nothing; wrong confirmation; another merchant's rows untouched; the same phone can book again after deletion; rollback on failure.

---

## Package 15. Documents and final check

Create `docs/stage-1-founder-setup.md` in simple English, with numbered steps and no secret values:

1. Cloudflare R2: two private buckets, `typein-media-staging` and `typein-media-production`. No public address, custom domain or DNS change. One API key per bucket with Object Read & Write, limited to that bucket. List the four storage setting names. `PUBLIC_API_URL` must be correct in each environment, because photo addresses use it.
2. Meta: the four new templates exactly as in Package 4. Staging uses separately named templates that point to the staging dashboard, selected with the four template settings. Keep `OWNER_ALERT_TEMPLATE_SET=v1` until all four are approved, then change it to `v2`.
3. The webhook must point to the environment being tested, otherwise "VERIFY" messages do not arrive. Alerts still go to email.
4. All new Railway setting names, and which are secret.
5. Railway scheduled service: `python -m app.jobs.owner_alerts --deliver-due`, every 10 minutes, with `OWNER_ALERT_DELIVERY_ENABLED=true`. Run `--check-config` and the dry run first.
6. Order for staging, then production: back up → apply the migration → deploy the API → check `/ready` shows `10ac00000007` → deploy the dashboard and storefront → start the scheduled service. Mention that the old API reports "not ready" between the migration and the API deploy, so do both together.
7. How to go back: redeploy the previous API, dashboard and storefront; the added columns may stay, but `/ready` of the old API expects the old revision, so explain the exact safe steps for this repo.
8. Phone test list with empty result boxes: Android and iPhone; opened from WhatsApp and from Instagram; GPay, PhonePe and Paytm; copy UPI ID, scan QR from another phone, UPI app button on and off; photo from an iPhone; alert opens the right booking after sign-in; customer message opens the owner's own WhatsApp.

Update `docs/LIVE_AUDIT_STATE.md`, `docs/MVP_PROGRESS.md`, `docs/meta-whatsapp-handoff.md` and `docs/mvp-owner-release.md` with a dated Stage 1 entry. Do not rewrite older entries. Do not claim anything was deployed or tested on a real phone.

---

## P. Existing tests that must change with the behaviour

Update these on purpose, and list each changed expectation in the report:

- `unit_tests`: `test_whatsapp_delivery.py`, `test_whatsapp_confirmation.py`, `test_manage_booking.py`, `test_unified_changes.py`, `test_upi_advances.py`, `test_pilot.py`, `test_onboarding.py`, and any fake merchant or booking that lacks a new field.
- `e2e/mocked/flows.spec.mjs`, `e2e/full/*.spec.mjs`, `e2e/full/helpers.mjs`, `e2e/acceptance/*.spec.mjs`: the button "Confirm booking & WhatsApp updates" is now "Confirm booking" or "Hold my time and pay"; "Stop WhatsApp updates for this booking" has new text; owner alerts contain the booking URL; customers get no message from the typein number.
- `e2e/mock-api.mjs`: add the new fields and endpoints.

New browser journeys, at 390 px and desktop width:

1. Customer books → sends details to the business → owner sees "Messages to send" → opens the message.
2. Customer pays: copies the UPI ID → "I've paid" → owner checks → confirmed message.
3. Owner adds a photo and a question → both show on the store.
4. Owner changes the slug → the old link redirects.
5. Alert link → sign in → the exact booking opens.
6. 90-minute service with a 30-minute interval and a 15-minute gap.

---

## Q. Checks to run

Run the relevant tests after each package and this full list at the end. Commit before the container tests. Report real results. If something cannot run, write exactly why; never report it as passed.

```
backend:    python -m ruff check app unit_tests alembic
            python -m pytest unit_tests/test_waitlist.py
            python -m pytest unit_tests --ignore=unit_tests/test_waitlist.py -p unit_tests.no_io_guard
            python -m scripts.check_database_free
storefront: npx next typegen, npx tsc --noEmit, and the existing lint command
dashboard:  npx tsc -b and npm run lint
root:       node e2e/prepare.cjs
            node e2e/run.cjs mocked
            node e2e/verified-local.cjs backend
            node e2e/verified-local.cjs full
            node e2e/verified-local.cjs acceptance
            node --test e2e/*.test.cjs scripts/*.test.cjs e2e/*.test.mjs landing/scripts/*.test.mjs
            python scripts/verify_release_gates.py
```

`TYPEIN_E2E_PYTHON` must point to the team Python above. Run production builds of the dashboard and storefront with the public values that `check_release.cjs` expects and a placeholder Turnstile site key. Review screenshots of every changed screen at 390 px for cut-off text and overlapping buttons.

Before finishing, search the final code and confirm:

- No `https://app.typein.co/` string is used for an alert.
- No route or job sends a WhatsApp message to a customer, except a reply to someone who messaged the typein number.
- No new log line contains a name, phone, email, private link, message text, code or image address.
- `git diff --stat` from the base contains only files needed for these packages.

---

## R. Final report format

Reply with exactly these headings, in simple English. The founder will paste it to a reviewer.

```
STAGE 1 REPORT
Branch / base SHA / final SHA:
Working tree clean: yes/no
Pushed or deployed: no

PACKAGES
1. Database and settings: DONE / PARTLY / NOT DONE. Commit. What is missing, if anything.
... 15

DATABASE
Head revision:
New tables and columns:
Upgrade, downgrade and old-app checks:

TESTS
Command | before Stage 1 | after Stage 1 (passed/failed/skipped)
Failures that already existed:
New failures:
Not run, and why:

CHANGED TEST EXPECTATIONS
File | old | new | package

DEVIATIONS FROM THE PROMPT
What | why | effect

SCREENSHOTS
Paths of the 390 px screenshots

FOUNDER MUST DO
Numbered list

FOUNDER MUST REVIEW
Privacy and terms text, and anything else

KNOWN RISKS OR QUESTIONS

NEXT
"Stage 1 complete, ready for review" or "Continue from package N"
```

Write DONE only when the code, its tests and its screens are finished. A plan, a stub or a skipped test is not DONE.

---

## S. Do not build in Stage 1

Quick add, next-visit reminders, packages and plans, fees, attendance registers, booking for several people, quotes, event dates, orders, trips, stays, new business types, connecting an owner's WhatsApp to the API, Instagram automation, AI replies, automatic payment confirmation, an app, staff logins, or a new visual design. If you notice a need for one of these, write one line in the report.
