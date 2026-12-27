# typein Stage 1: last fixes and production release

The founder tested Stage 1 on staging with real phones, and every step worked. He **approves everything in this document, including the production release in Part B**, but only if every stop condition is clear.

Do Part A, then Part B, without stopping between them. Send one report at the end.

**Never:** read, print or ask for a secret; change GoDaddy, Razorpay or Meta settings; touch the waitlist service, the landing project or `main`; turn on public signup; delete a branch, snapshot, service, bucket or deployment; send a WhatsApp message by hand.

---

## Part A. Last fixes, on staging first

Worktree `C:\Users\vinayachandran\Documents\Codex\typein-stage-1`, branch `codex/stage-1`, current release `579f73422d73173e3ed2d75c38ac06eb42e9674f`.

1. **A customer must never be blocked at "I've paid".** In `api/v1/manage.py`, `claim_payment` repeats the limit of three bookings per phone in 24 hours. That blocks a regular customer whose booking was added by the owner, possibly after they already paid. Remove this check from `claim_payment` only. Keep the limit when a customer creates an online booking, the one-active-hold rule, and the rule that only one payment per customer can be waiting for a check.
   Test: three earlier bookings in 24 hours, then an owner-added booking with an advance. The customer opens the link and "I've paid" works. A fourth **online** booking is still refused.
2. **Attendance buttons only after the visit starts.** Add `can_mark_attendance` to `OwnerBooking`: true when the status is CONFIRMED and the start time has passed in the business timezone. Show "Mark attended" and "Mark no-show" only when it is true, on the booking card and in the class roster. The API rule stays the same. Corrections within 24 hours still work.
   Test: before the start, exactly at the start, after it, and a class roster for a future date.
3. Save this file as `docs/STAGE_1_GO_LIVE_PROMPT.md`. Run the full check list from section E of `docs/STAGE_1_FINAL_PROMPT.md` on the final commit. Everything must pass. Call this commit **LIVE**.
4. Push only `codex/stage-1`. Deploy LIVE to the staging API, both staging jobs, and both staging addresses. Check `/health`, `/ready`, the test store and the dashboard.
5. Change the staging alert job schedule from every 10 minutes to once an hour, to reduce database use.

---

## Part B. Production

### Targets

| Item | Production value |
|---|---|
| Railway project / environment | `4c4826a8-0f8d-4ca3-8414-9f0cec36fed7` / `a6c41c6a-c254-430f-8a66-e1397afe3c6d` |
| Railway V1 API service | `546c1a05-8d81-41ca-9ae5-c0cdea80f68a` (`https://api.typein.co`) |
| Trial reminder job | `17dead1c-9de3-4a78-a2c1-b5825f1df66d` |
| Neon project / branch | `lingering-pond-95020638` / `br-noisy-rice-ax5wgylc` |
| Vercel | production of the dashboard (`https://app.typein.co`) and the store (`https://typein.co`) |
| Current production commit | `613231d1c6c0c7c2a81accad0bf779c5a845a5b1`, schema `10ac00000006` |

### B1. Check first. Stop if one of these fails

1. Part A is complete, and staging runs LIVE without errors.
2. The live services match the table. The production API is on schema `10ac00000006`.
3. The production API uses Neon branch `br-noisy-rice-ax5wgylc`. Confirm it by comparing masked host names only.
4. Railway production has no unrelated waiting changes. The two setting names `MEDIA_S3_ACCESS_KEY_ID` and `MEDIA_S3_SECRET_ACCESS_KEY` exist on the V1 API service. If they are missing, continue without them and list it for the founder.
5. Count merchants and bookings. Zero is expected. If there are any, continue only if the counts can be compared before and after.
6. Write down the current API, dashboard and store deployment ids, as the way back.

### B2. Backup and database

1. Create a fresh Neon snapshot or recovery branch of production, and check that it exists. If it cannot be created, stop. Never delete an old one.
2. Use the same reviewed SQL file that was applied to staging, SHA-256 `2ed1f83493667e6fcd7e8c85041d4c4d5d6f2b2f4f95954e301c147ff2989796`. Check the SHA-256 first. If it differs, stop.
3. The founder approves applying it once to production, in one transaction. If your tools cannot do this safely, give the founder the file and exact Neon steps, and wait for "SQL applied".
4. Check for one row with `10ac00000007`, unchanged counts and the five new tables. Continue at once, because the old API is not ready from this moment.

### B3. API

Set the V1 API to branch `codex/stage-1` at LIVE. Keep every other build and start setting. Set only:

```
APP_REVISION=<LIVE>
MEDIA_S3_ENDPOINT_URL=https://c8e5d96101891db259e2937227220eb3.r2.cloudflarestorage.com
MEDIA_S3_BUCKET=typein-media-production
WHATSAPP_PUBLIC_NUMBER=+918825505430
OWNER_ALERT_TEMPLATE_SET=v1
```

Check that `PUBLIC_API_URL`, `PUBLIC_DASHBOARD_URL` and `PUBLIC_STOREFRONT_URL` are `https://api.typein.co`, `https://app.typein.co` and `https://typein.co`. Read the full list of waiting changes before accepting: only these changes and the founder's two storage keys. Accept once. `/health` must show LIVE and `/ready` must show `10ac00000007`.

### B4. Dashboard and store

Only after the API is ready. Create production deployments of both projects from the exact commit LIVE, the same way as the December release of `613231d1`. Do not merge to `main`. Both must be READY, with target Production and commit LIVE, and use only `https://api.typein.co/api/v1`.

### B5. Jobs

1. Create `typein-v1-owner-alerts` in production, using the same pattern as staging: restart policy NEVER with no retry limit, no public address, and references to the production V1 API service for the database, email, WhatsApp and Sentry settings. Use the production dashboard and store addresses.
2. Run `--check-config`, then the dry run. Then set `OWNER_ALERT_DELIVERY_ENABLED=true` on this job only, command `python -m app.jobs.owner_alerts --deliver-due`, schedule `*/10 * * * *`. Confirm one automatic run.
3. Move the trial reminder job to LIVE. Keep its command and schedule.

### B6. WhatsApp templates

If you have a Meta connection, read the status of `owner_new_booking_v2`, `owner_payment_check_v1`, `owner_booking_changed_v2` and `owner_payment_reminder_v1`. Read only.

- All four APPROVED and UTILITY: set `OWNER_ALERT_TEMPLATE_SET=v2` on **both** the production API and the production alert job, and redeploy the same commit. The founder's live test will then check them.
- Otherwise keep `v1` everywhere and report the status.

### B7. Check the live site

Read only. Create no booking, account or waitlist entry.

1. `typein.co`, `/pricing`, `/privacy`, `/terms`, `/refund-policy`, `app.typein.co/login` and `/signup` open and show the new text.
2. API health, readiness and CORS are correct. An unknown photo address gives 404.
3. No new errors in Railway. No personal data in logs.
4. The waitlist service, landing project, `main` and public signup are unchanged.

### B8. If production fails

- **Before the database change:** put the previous deployments back.
- **After it, and nothing new was saved:** follow section 5 of `docs/stage-1-founder-setup.md`. Never change the revision by hand.
- **Otherwise:** keep the new database and fix forward on the same branch, with the full checks.

Tell the founder at once if the live site is not working.

---

## Report

```
STAGE 1 GO-LIVE REPORT
LIVE commit:
Part A: fix 1, fix 2, full checks, staging deployment
Production checks B1 1 to 6:
Backup: name and time
Database: before, after, SQL SHA-256 matched yes/no, counts
API: commit, /health, /ready
Dashboard and store: commit, READY
Jobs: configuration, dry run, first automatic run
WhatsApp templates: status, v1 or v2 in use
Live site checks 1 to 4:
Photo storage key names present: yes/no
Problems and how they were fixed:
Unchanged: main, waitlist, landing, public signup, GoDaddy, Razorpay
FOUNDER MUST DO: numbered
```

Write PASS only for what you saw working. Update the progress and audit documents in this worktree with a dated entry.
