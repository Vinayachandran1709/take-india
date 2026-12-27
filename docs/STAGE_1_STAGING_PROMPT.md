# typein Stage 1: final polish and staging release

The founder has reviewed the final report and **approves everything in this document for STAGING**. This includes one push of `codex/stage-1`, the staging database migration, the staging Railway changes, the staging Vercel previews and the two staging addresses. It does **not** approve anything in production.

Do all parts in order without stopping between them. Send one report at the end (Part 8).

## Exact targets

| Item | Staging value |
|---|---|
| Worktree and branch | `C:\Users\vinayachandran\Documents\Codex\typein-stage-1`, `codex/stage-1`, expected commit `1333d945ec78060581637c56b903da2ee7319d11` |
| GitHub | `Vinayachandran1709/take-india` |
| Railway project / environment | `4c4826a8-0f8d-4ca3-8414-9f0cec36fed7` / `f995342c-d25e-4167-b926-18a59712c17e` |
| Railway API service | `typein-v1-api`, `04aa0697-24aa-4a9f-a6f2-16aff7916a42` |
| API address | `https://typein-v1-api-staging.up.railway.app` |
| Neon project / branch | `lingering-pond-95020638` / `typein-v1-staging` (`br-old-recipe-ax2f0gli`) |
| Dashboard address | `https://take-india-dashboard-git-43e1ca-imvinayachandran-1720s-projects.vercel.app` |
| Store address | `https://take-india-storefron-git-206747-imvinayachandran-1720s-projects.vercel.app` |
| Test business | `studio-saanjh` |

These values come from the 22 and 23 December records. Check them against the live services first. If one has changed, use the current staging one and report it. Never guess between two.

**Never touch:** Railway environment `a6c41c6a-c254-430f-8a66-e1397afe3c6d`, Neon branch `br-noisy-rice-ax5wgylc`, `api.typein.co`, `app.typein.co`, `typein.co`, `main`, the waitlist service, the landing project, Meta, GoDaddy, Razorpay, or existing Cloudflare buckets. Do not delete any branch, snapshot, service or deployment.

**Secrets:** never read, print, copy or ask for a secret value. You may check only that a setting name exists.

---

## Part 1. Small fixes before release

Use this exact text. Change nothing else.

1. **Refund rule buttons are misplaced on phones.** In `dashboard/src/index.css` the rule `label > input:not([type='checkbox'])` also stretches radio buttons, so they sit alone above their text. Exclude `radio` too, also in the focus rule. In `UpiSettings`, each radio sits to the left of its text, and the hours box stays inside the first sentence.
2. **Checkbox spacing.** Several checkboxes touch their label ("☐Sunday", "☐The customer agreed", "☐The ₹1 reached my account", "☐Free demo class"). Use `flex items-start gap-2` on those labels in Settings, Add a booking, Services and onboarding.
3. In `ContactChecks`, show "Until your WhatsApp number is confirmed, alerts go to your email." only while it is not confirmed.
4. Replace leftover technical text:

| Now | New |
|---|---|
| "Configure what customers can reserve and who can deliver appointments." | "Add what customers can book and who does it." |
| "Free demo class (price/advance forced to ₹0)" | "Free trial class (customers pay nothing)" |
| "Price and advance are forced to ₹0. Existing booking demo eligibility is retained." | "Customers pay nothing for this service." |
| "Booking changes use your unified rule in Business settings." | "The rules for changing a booking are in Settings." |
| "Assigned staff (none uses merchant-wide resource)" | "Who does this service? Leave empty if you do not assign staff." |
| "Manage the unified business policy" | "Change this in Settings" |
| "Choose your unified policy" | "Choose one rule for all services" |
| "One cutoff applies to cancellation and rescheduling for every service. …" | "One rule for every service. Customers can change a booking until this many hours before it starts. After that, they contact you." |
| "When staff are hidden, an available professional is assigned internally. …" | "If you hide staff, typein picks someone who is free. Customers can still move a booking when online cancelling is off." |
| Store page: "Refunds are handled offline by the business. A payment claim needs owner verification." | "The business checks each payment and returns money directly when it is due." |
| Payment panel: "Could not record your claim. Refresh to check before retrying." | "We could not save this. Refresh the page before you try again." |

5. Update the tests that check this text. Take new 390 px screenshots of Settings (UPI section), Services, Add a booking and the store page, and look at them.
6. Save this file as `docs/STAGE_1_STAGING_PROMPT.md`. Commit. Run the full check list from section E of `docs/STAGE_1_FINAL_PROMPT.md` on that commit. Everything must pass before Part 2.

Call the resulting commit **RELEASE**. Use this exact commit everywhere below.

---

## Part 2. Checks before any change

Read only. Record the results.

1. Staging API `/health` and `/ready`: current commit and schema. Expected schema `10ac00000006`.
2. Staging database: exactly one row in `alembic_version`, `10ac00000006`, and counts of merchants and bookings only.
3. Confirm the staging API really uses Neon branch `br-old-recipe-ax2f0gli`, without printing the connection address. For example, compare the masked host endpoint shown by Railway and Neon. If you cannot confirm it, stop here and tell the founder what to check.
4. Railway staging has no unrelated waiting changes. The founder may already have added `MEDIA_S3_ACCESS_KEY_ID` and `MEDIA_S3_SECRET_ACCESS_KEY` to the API service. Keep them. If they are missing, continue; photos then show the "not ready" message, and you list this under "Founder must do".
5. Record the current production API commit, production dashboard and store deployment ids, and `main` SHA, to prove at the end that they did not change.

---

## Part 3. Push

Push only this branch, with no force: `git push origin RELEASE:refs/heads/codex/stage-1`. Confirm the remote SHA. Do not open a pull request. Automatic Vercel previews are expected and approved. If the landing project shows a cancelled build, that is normal.

---

## Part 4. Backup and database

1. Create a new Neon snapshot or recovery branch of `typein-v1-staging`. Check that it exists. If the plan limit blocks it, stop and tell the founder. Do not delete an old one.
2. Create the exact one-step SQL offline for `10ac00000006:10ac00000007`, with the same guard as the other release SQL (`guarded_sql`). Check that it contains only Stage 1 changes. Record its SHA-256.
3. The founder approves applying this SQL to **staging only**. Apply it once, in one transaction, to `br-old-recipe-ax2f0gli`. If your tools cannot apply it safely, give the founder the SQL file and the exact Neon SQL Editor steps, and wait for "SQL applied".
4. Check: one row, `10ac00000007`; same merchant and booking counts as before; the five new tables exist; existing services have a payment choice; existing merchants have a refund rule.

The old API reports "not ready" from now until Part 5 is done. Go straight on.

---

## Part 5. API and alert job on Railway

**API service `typein-v1-api`.** Set the source to branch `codex/stage-1` at RELEASE. Keep root `/backend`, Dockerfile, start command, one worker, one copy and the `/ready` check. Set only these non-secret values:

```
APP_REVISION=<RELEASE>
MEDIA_S3_ENDPOINT_URL=https://c8e5d96101891db259e2937227220eb3.r2.cloudflarestorage.com
MEDIA_S3_BUCKET=typein-media-staging
WHATSAPP_PUBLIC_NUMBER=+918825505430
OWNER_ALERT_TEMPLATE_SET=v1
```

Check these existing public values and correct them only if they are wrong: `PUBLIC_API_URL` = API address, `PUBLIC_DASHBOARD_URL` = dashboard address, `PUBLIC_STOREFRONT_URL` = store address, `CORS_ORIGINS` includes both. Leave `MEDIA_PUBLIC_BASE_URL` and `OWNER_ALERT_DELIVERY_ENABLED` unset on the API.

Look at the full list of waiting changes before accepting. It must contain only the changes above and the founder's two storage keys. Accept once. Then check `/health` shows RELEASE and `/ready` shows `10ac00000007`.

**New service `typein-v1-owner-alerts-staging`.** Copy the working pattern of `typein-v1-reminders-staging`: same source and commit, root `/backend`, same region, one copy, no public address, no health check, restart policy NEVER with the retry limit left out. Settings: `ENVIRONMENT=staging`, `APP_REVISION`, `TAKE_INDIA_ENV_FILE` empty, `OWNER_ALERT_TEMPLATE_SET=v1`, `PUBLIC_DASHBOARD_URL`, `PUBLIC_STOREFRONT_URL`, and Railway references to the staging API service for `DATABASE_URL`, `RESEND_API_KEY`, `EMAIL_FROM`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_API_TOKEN` and `SENTRY_DSN` if it exists there.

Run in this order, checking the output each time:

1. `python -m app.jobs.owner_alerts --check-config`
2. `python -m app.jobs.owner_alerts` (dry run; nothing may be waiting from old data)
3. Set `OWNER_ALERT_DELIVERY_ENABLED=true` on this job only, command `python -m app.jobs.owner_alerts --deliver-due`, schedule `*/10 * * * *`. Confirm one automatic run succeeds.

Update `typein-v1-reminders-staging` to RELEASE as well, without changing its command or schedule.

**Photo storage.** If both keys exist, run once in the staging API environment: `python -m app.jobs.check_media --check-config`, then `python -m app.jobs.check_media --round-trip --confirm-bucket typein-media-staging`. Report PASS or FAIL only.

---

## Part 6. Dashboard and store on Vercel

1. The Preview settings are saved per branch. After the push, add the same four public settings to branch `codex/stage-1` that `codex/v1-final-input-fixes` has: `VITE_API_URL` for the dashboard; `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WAITLIST_API_URL` and `NEXT_PUBLIC_TURNSTILE_SITE_KEY` for the store. All must point to staging. Preview only; never Production.
2. Build both projects from RELEASE again, because the automatic builds may have started before the settings existed. Both must be READY, with target Preview and the exact commit.
3. Move only the two staging addresses in the table to the new deployments, so the founder's links stay the same.
4. Check in the built files that both use only the staging API, and that the store's sign-up link opens the staging dashboard.

---

## Part 7. Test on staging

Use the staging sites in a browser at phone width. Use clearly fake customers named "Stage One Test". Use the phone numbers and login the founder controls; if you are not signed in, open the sign-in page and let the founder sign in himself. Never ask for a password in chat.

1. The store opens, shows "Appointment" or "Class", free times load, and the security check on the booking form works.
2. Book without payment. The booking appears in the dashboard, "Messages to send" shows it, and the message sheet opens with the right text. Do not press send in WhatsApp.
3. Set one test service to a fixed advance. Book it. Check the payment screen, copy buttons and "I've paid". No real payment. The owner sees "Payments to check". Accept it. Then make another and reject it.
4. The owner alert for these bookings: while the WhatsApp number is not confirmed, exactly one email per alert, and its link opens the right booking after sign-in.
5. If storage works: add, reorder and remove a photo. Check it on the store.
6. Add and show two common questions.
7. Move and cancel a booking as customer and as owner. Check the money text.
8. An older staging booking and service still open correctly.
9. Railway and Sentry show no new errors, and no name, phone, email or link in logs.
10. Afterwards cancel the test bookings and put the test service back as it was. Do not delete other data.

If something fails, fix it in the worktree, run the related tests and the full checks, commit, push the new commit and repeat Parts 5 to 7 for that commit. Do not leave a failed step for later.

Finally, confirm that everything recorded in Part 2 step 5 for production is unchanged.

---

## Part 8. Report

```
STAGE 1 STAGING REPORT
RELEASE commit:
Polish fixes: done / not done, with screenshots
Local checks on RELEASE: every command, passed / failed
Backup: name and time
Database: before, after, SQL SHA-256, counts unchanged yes/no
API: commit, /health, /ready
Alert job: configuration, dry run, first automatic run
Photo storage: PASS / FAIL / keys missing
Dashboard and store: address, commit, READY
Staging tests 1 to 10: PASS / FAIL and what was seen
Alert emails sent: number
Problems found and fixed:
Production unchanged: yes/no, with proof
FOUNDER MUST DO: numbered, only what you could not do
LINKS FOR THE FOUNDER'S PHONE TEST: store, dashboard, and the test service
```

Do not write PASS for anything you did not see working. Update `docs/MVP_PROGRESS.md` in this worktree with a dated entry.
