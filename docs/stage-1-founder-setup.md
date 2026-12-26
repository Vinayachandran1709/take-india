# Stage 1 founder setup

Run these steps on staging first. Repeat them for production only after reviewing staging and the phone checks.

## 1. Prepare the two private photo buckets

1. Use the existing Asia-Pacific buckets, `typein-media-staging` and `typein-media-production`. Keep the public address off and use no custom domain. There is no DNS change.
2. In each environment, enter a separate R2 key with **Object Read & Write**, limited to its own bucket. Enter the key privately in Railway. typein serves public images through its API while the buckets stay private.
3. Verify `PUBLIC_API_URL` points to the API in that environment. Leave `MEDIA_PUBLIC_BASE_URL` empty to use that API's `/api/v1/media` path.
4. Run `python -m app.jobs.check_media --check-config` in the matching backend environment. For a staging-only storage test, use `python -m app.jobs.check_media --round-trip --confirm-bucket typein-media-staging`. The test creates and deletes just its own temporary object and reports PASS or FAIL.

## 2. Review the WhatsApp templates and callback

1. In Meta WhatsApp Manager, open **Message templates** in the typein messaging account. Review the status, language, category, exact wording and button of `owner_new_booking_v2`, `owner_payment_check_v1`, `owner_booking_changed_v2` and `owner_payment_reminder_v1`. They were submitted before this Stage 1 code run. This run did not refresh their status.
2. Keep `OWNER_ALERT_TEMPLATE_SET=v1` in staging. The new buttons point to the production dashboard. In production, keep v1 until all four templates are approved and you have checked the button destinations. Then set v2 only in the environment that should use those production destinations.
3. Confirm the WhatsApp callback and messages subscription point to the environment where you are testing an owner sending **VERIFY**. Use that environment's verify setting privately. Restore the production callback after a staging test. Owner alerts can still go to email if WhatsApp is unavailable or the owner's number is unconfirmed.

## 3. Complete the Railway variables

Fill private settings in Railway's Variables page for the matching environment.

| Setting | Staging | Production | Secret | What stops working if absent or wrong |
| --- | --- | --- | --- | --- |
| `MEDIA_S3_ENDPOINT_URL` | `https://c8e5d96101891db259e2937227220eb3.r2.cloudflarestorage.com` | Same account endpoint | No | Photo uploads and the photo proxy |
| `MEDIA_S3_BUCKET` | `typein-media-staging` | `typein-media-production` | No | Photo uploads and the photo proxy |
| `MEDIA_S3_ACCESS_KEY_ID` | Staging bucket key ID, privately | Production bucket key ID, privately | Yes | Photo uploads and the photo proxy |
| `MEDIA_S3_SECRET_ACCESS_KEY` | Staging secret, privately | Production secret, privately | Yes | Photo uploads and the photo proxy |
| `MEDIA_PUBLIC_BASE_URL` | Empty | Empty | No | Optional override. Empty uses the API path |
| `PUBLIC_API_URL` | Current staging API origin | `https://api.typein.co` | No | Generated photo links point to the wrong environment |
| `WHATSAPP_PUBLIC_NUMBER` | `+918825505430` | `+918825505430` | No | The owner cannot open the VERIFY chat from the dashboard |
| `OWNER_ALERT_TEMPLATE_SET` | `v1` | `v1` until all four checks above pass, then `v2` | No | Empty uses v1. A wrong template choice can prevent WhatsApp alerts |
| `WHATSAPP_OWNER_NEW_BOOKING_BUTTON_TEMPLATE` | Default `owner_new_booking_v2` | Same default | No | New booking template in the v2 set |
| `WHATSAPP_OWNER_BOOKING_CHANGED_BUTTON_TEMPLATE` | Default `owner_booking_changed_v2` | Same default | No | Changed booking template in the v2 set |
| `WHATSAPP_OWNER_PAYMENT_CHECK_TEMPLATE` | Default `owner_payment_check_v1` | Same default | No | Payment-check template in the v2 set |
| `WHATSAPP_OWNER_PAYMENT_REMINDER_TEMPLATE` | Default `owner_payment_reminder_v1` | Same default | No | Payment reminder template in the v2 set |
| `OWNER_ALERT_DELIVERY_ENABLED` | `false` during checks, then `true` on the alert job | `false` during checks, then `true` on the alert job | No | The scheduled alert job refuses delivery |

The owner alert job also needs the matching `DATABASE_URL`, `EMAIL_FROM` and `RESEND_API_KEY` for fallback email, and the existing WhatsApp sender, account and access settings for WhatsApp alerts. Use the environment's `PUBLIC_DASHBOARD_URL` for v1 booking links.

## 4. Release in this order

1. Take a fresh recovery point. Verify the database name, branch and current revision `10ac00000006` before applying the reviewed Stage 1 migration. Review the offline one-step SQL for `10ac00000006:10ac00000007`, using the repository migration instructions and an environment with dotenv disabled. The founder applies the reviewed migration separately.
2. Deploy the Stage 1 API right after the migration. The old API is unready on revision `10ac00000007`. Check the new API's `/ready` gives that revision before releasing either frontend.
3. Deploy the matching dashboard and storefront after API readiness. Confirm both target the intended API and the correct storefront/dashboards open.
4. Create the separate Railway scheduled service with restart policy **Never**. Omit the retry limit. Its command is `python -m app.jobs.owner_alerts --deliver-due`, every 10 minutes (`*/10 * * * *`). Do not replace the existing API or trial-reminder services.
5. Before scheduling, run `python -m app.jobs.owner_alerts --check-config` and then `python -m app.jobs.owner_alerts` (dry run). Check the reported settings and counts. Set `OWNER_ALERT_DELIVERY_ENABLED=true` on the scheduled service only when ready for real delivery.

## 5. Recover safely

1. Stop the Stage 1 alert schedule before rolling back. Take a separate recovery point of the current database and preserve the release evidence.
2. The previous frontend builds can be reassigned to their prior deployment. Pair them with a compatible API. The previous API checks for revision `10ac00000006`. Keeping the added columns and the revision at `10ac00000007` leaves that binary unready. Do not change the revision by hand.
3. If the database has accepted any Stage 1 writes, preserve the current schema and use a Stage 1-compatible API with a reviewed forward fix. This includes new questions, private links, media, alerts, customer choices and booking terms. Do not downgrade a live database with new records.
4. If no Stage 1 state was written, rehearse the guarded one-step downgrade on an isolated restore first. The founder can then apply the reviewed downgrade during the coordinated rollback and redeploy the previous API and both frontends. Confirm `/ready` reports `10ac00000006` before resuming service. If a guard refuses, stop and use the forward-fix path.
5. The data-deletion command is never scheduled. Run its default dry run first. Its database changes are transactional. Photo cleanup runs after commit to avoid holding database locks during storage calls. A reported cleanup failure needs a separate private storage review. Removing a photo record stops new API reads even if a storage object could not be removed. Copies already downloaded or cached can remain.

## 6. Phone checks

| Check | Result |
| --- | --- |
| Android opened from WhatsApp | ☐ |
| Android opened from Instagram | ☐ |
| iPhone opened from WhatsApp | ☐ |
| iPhone opened from Instagram | ☐ |
| GPay, PhonePe and Paytm | ☐ |
| Copy UPI ID and copy amount | ☐ |
| Scan QR from another phone | ☐ |
| UPI app button on and off | ☐ |
| Upload a photo from an iPhone | ☐ |
| Owner alert opens the correct booking after sign-in | ☐ |
| Customer message opens the business's own WhatsApp | ☐ |

Review the Privacy and Terms pages and the customer message text before enabling Stage 1 in production. Keep the public sign-up decision and billing verification separate from these steps.
