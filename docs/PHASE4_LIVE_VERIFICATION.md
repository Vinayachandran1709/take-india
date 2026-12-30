> **Old, do not use.** This file is history. Use [CLAUDE.md](../CLAUDE.md) and [README.md](../README.md).

# Phase 4 • typein live execution and deploy sheet

**Owner only. None of these release actions has run for this candidate.** Use Windows CMD, one block and one environment at a time. Stop on any nonzero exit, unexpected target, missing backup, stale source, unreviewed provider diff or lost evidence. Record PASS or FAIL, IST time, operator and a redacted evidence reference for each checkbox. Never paste credentials, raw URLs containing private tokens, request bodies, or customer details in this sheet.

Current final-input staging range is 10ac00000005 to 10ac00000006; use the guarded staging preview in mvp-owner-release.md only after fresh staging verification. Production remains last-verified9e72b1a430c6 and needs a fresh exact target/head check plus whole-range SQL review. No code-only rollback to an older binary after choosing new privacy/cancellation policies; forward fix preserves history. Existing INR1,499 subscription/ticket records remain historical; new subscriptions/resubscriptions are INR1,999, with explicit legacy-plan mapping before rollout.

## A • Before any release

- [ ] Owner approves the exact final SHA and the intended environment separately. Check GitHub, Railway and Vercel automatic triggers first. Keep public acquisition paused and arrange a short maintenance window. Drain writes before backup and keep the old API out of traffic during schema changes. Old readiness expects `9e72b1a430c6`. The new API expects `10ac00000006`.
- [ ] Run the local gate in a clean shell with dependencies installed. Review `docs/migrations/pilot_upgrade.sql` and the guarded reverse script. Never use the full disposable schema on a shared environment.
- [ ] Establish the approved source on GitHub through the owner's normal reviewed publication process. Do not point Vercel at an unpublished SHA. No merge to main is needed. Check the following outputs against the approved full SHA. Stop if status is dirty, the branch differs, or the remote ref is missing or different.

```bat
cd /d "C:\Users\vinayachandran\Documents\Codex\typein-v1-pilot-fixes"
git status --short --branch
git rev-parse HEAD
git ls-remote --heads origin refs/heads/codex/v1-pilot-fixes
for /f %i in ('git rev-parse HEAD') do set "RELEASE_SHA=%i"
"C:\Github_folder\take-india\backend\.venv\Scripts\python.exe" scripts\verify_release_gates.py
certutil -hashfile docs\migrations\pilot_upgrade.sql SHA256
```

Use a private, authenticated CLI session. Verify project and branch names against the actual provider UIs first. Confirm in the provider that both API database variables map to the same chosen Neon branch and `neondb`, with `DIRECT_DATABASE_URL` using the direct connection. Inject only that environment’s credentials privately. No secret values go in commands. The verifier’s `--require-env api`, `--require-env dashboard` and `--require-env storefront` modes check variable names in the corresponding build/runtime environment only. Never copy production secrets locally just to satisfy these checks.

## B • Staging first, then repeat for production only after staging sign-off

Use **one** target block. Recheck the account, branch, service IDs and project root before switching. The production waitlist and legacy landing are out of scope.

**Staging**

```bat
set "ENVIRONMENT=staging"
set "PARENT=br-old-recipe-ax2f0gli"
set "R_ENV=f995342c-d25e-4167-b926-18a59712c17e"
set "R_SERVICE=04aa0697-24aa-4a9f-a6f2-16aff7916a42"
set "API_ORIGIN=https://typein-v1-api-staging.up.railway.app"
```

**Production** • requires separate go-ahead, private mapping and a fresh backup.

```bat
set "ENVIRONMENT=production"
set "PARENT=br-noisy-rice-ax5wgylc"
set "R_ENV=a6c41c6a-c254-430f-8a66-e1397afe3c6d"
set "R_SERVICE=546c1a05-8d81-41ca-9ae5-c0cdea80f68a"
set "API_ORIGIN=https://api.typein.co"
```

### Backup and schema

- [ ] Confirm Neon project `lingering-pond-95020638` and selected parent. Create a fresh [Neon recovery branch](https://neon.com/docs/cli/branches), with ordinary output suppressed to keep connection details private. Protect and restrict the copy, verify it exists, check parent, restore point and retention in Neon. Record its ID securely. This is a recovery point. An isolated restore rehearsal is a separate check. Never attach application traffic or test suites to the copy.

```bat
set "BACKUP=pre-pilot-%ENVIRONMENT%-%RELEASE_SHA:~0,10%-%RANDOM%"
neon branches create --project-id lingering-pond-95020638 --parent "%PARENT%" --name "%BACKUP%" >nul 2>&1 && echo BACKUP_CREATED
```

- [ ] In Neon SQL Editor on the intended parent, confirm `SELECT current_database(), version_num FROM alembic_version;` yields exactly one `neondb` row at `9e72b1a430c6`. Confirm the same revision in CMD below. No shared DB-backed tests. Stop on unexpected results. Use a fresh private shell prepared for this environment. Preserve the selected target variables. If the direct connection is unavailable, stop.

```bat
cd /d "C:\Users\vinayachandran\Documents\Codex\typein-v1-pilot-fixes\backend"
set "TAKE_INDIA_ENV_FILE=NUL"
set "PILOT_PY=C:\Github_folder\take-india\backend\.venv\Scripts\python.exe"
if defined DIRECT_DATABASE_URL "%PILOT_PY%" -m alembic current 2>nul
"%PILOT_PY%" -m alembic heads
```

- [ ] Only the owner applies this exact reviewed upgrade. Expect `10ac00000006 (head)` from current and the single matching row in Neon. A missing success line means stop and inspect privately before any retry.

```bat
if defined DIRECT_DATABASE_URL "%PILOT_PY%" -m alembic upgrade 10ac00000006 >nul 2>&1 && echo UPGRADE_OK
"%PILOT_PY%" -m alembic current 2>nul
cd ..
```

### API

- [ ] Verify Railway root `/backend`, Dockerfile, one worker/replica, V1 ASGI app, access logging disabled, no predeploy SQL, readiness `/ready`. Check the pinned revision and `APP_REVISION` match. Reject unrelated pending changes and prevent a stale auto-deploy. Set `BILLING_TRIAL_DAYS` to 14, `BILLING_PLAN_AMOUNT_PAISE` to 199900 and `BILLING_GRACE_DAYS` to 3. Check public origins, explicit CORS, secure cookies, Turnstile hosts, Sentry and credentials. Keep Test and Live integrations separate. Owner can use the following [Railway CLI](https://docs.railway.com/cli/up) with an isolated Git archive. Do not upload the working directory. Confirm the service still uses the verified repository root layout. If the source has already deployed automatically, inspect it before deciding whether a second build is needed.

```bat
set "SRC=%TEMP%\typein-%ENVIRONMENT%-%RELEASE_SHA:~0,10%-%RANDOM%"
mkdir "%SRC%" && git archive -o "%SRC%.tar" "%RELEASE_SHA%" backend/app backend/alembic backend/alembic.ini backend/deployment backend/Dockerfile backend/requirements.txt && tar -xf "%SRC%.tar" -C "%SRC%"
if exist "%SRC%\backend\Dockerfile" railway up "%SRC%" --path-as-root --project 4c4826a8-0f8d-4ca3-8414-9f0cec36fed7 --environment "%R_ENV%" --service "%R_SERVICE%" --detach
```

- [ ] Wait for Railway SUCCESS. Require HTTP 200, expected release SHA, `ok` and `ready` at the new head. Check again after rollout.

```bat
curl.exe -fsS "%API_ORIGIN%/health"
curl.exe -fsS "%API_ORIGIN%/ready"
```

### Frontends

- [ ] Confirm project roots `storefront` and `dashboard`, actual team, selected environment and build variables. `NEXT_PUBLIC_API_URL` and `VITE_API_URL` must point to the selected API under `/api/v1`. Verify `NEXT_PUBLIC_TURNSTILE_SITE_KEY` and the separate `NEXT_PUBLIC_WAITLIST_API_URL`. Preview hosts must be allowlisted for staging cookies, CORS and Turnstile. Stop if cross-site sign-in cannot be verified. Never promote a staging-configured build.
- [ ] From the repo root with the same environment and verified SHA, create two [Git-sourced deployments](https://vercel.com/docs/rest-api/deployments/create-a-new-deployment) using [Vercel CLI](https://vercel.com/docs/cli/api). Staging omits `target` to request preview. Check the selected branch has no conflicting custom environment. Wait for READY and verify SHA and domains separately for each. Success output here confirms the request only.

```bat
node -e "const e=process.env;if(!/^[0-9a-f]{40}$/.test(e.RELEASE_SHA)||!['production','staging'].includes(e.ENVIRONMENT))process.exit(1);for(const n of ['storefront','dashboard'])require('fs').writeFileSync(e.SRC+'-'+n+'.json',JSON.stringify({name:'take-india-'+n,project:n==='storefront'?'prj_mJETEFAG15kfEvHVru8N2mW65jYz':'prj_HHu2k8i2xpsHVQmgcL1hHPMnFjmt',target:e.ENVIRONMENT==='production'?'production':undefined,gitSource:{type:'github',repoId:1357444435,ref:'codex/v1-pilot-fixes',sha:e.RELEASE_SHA}}),{flag:'wx'})"
vercel api "/v13/deployments?teamId=team_KCO9UvxyCbR2VDNZycXrZPjk" --method POST --input "%SRC%-storefront.json" >nul 2>&1 && echo STOREFRONT_REQUEST_OK
vercel api "/v13/deployments?teamId=team_KCO9UvxyCbR2VDNZycXrZPjk" --method POST --input "%SRC%-dashboard.json" >nul 2>&1 && echo DASHBOARD_REQUEST_OK
```

- [ ] Verify staging preview pair or `typein.co` and `app.typein.co`, correct SSL, 14 days and ₹1,999, video uncropped and one GTM on each of the seven marketing/legal pages only. Check no private paths in analytics, application logs or error reports. Verify login, refresh, logout, another account and customer isolation.

Environment ______ SHA ______ Backup ID ______ Schema ______ API ______ Storefront ______ Dashboard ______ Operator/time/evidence ______

## C • Owner validation on controlled accounts

For each row record PASS / FAIL, environment, time, masked reference and observation. Never retry a live debit to diagnose a failed test. Device actions and controlled provider sends need explicit authorization.

### Subscription billing

- [ ] **Test first.** Confirm Test keys, Test plan ₹1,999 monthly INR, one enabled Test webhook at the staging API under `/api/v1/webhooks/razorpay` with matching secret. Compare enabled `subscription.*` events with `billing_webhooks.EVENT_STATUS` (authenticated, activated, charged, pending, halted, paused, resumed, cancelled, completed). Use the official [Razorpay Subscriptions test flow](https://razorpay.com/docs/payments/subscriptions/test/).
- [ ] From the matching test dashboard choose Billing → Subscribe. Authenticate with the subscription test card from that guide. Find the resulting subscription by its subscription ID. Record authenticated separately. In Test Mode choose Charge this now → Success. Require a captured ₹1,999 payment, delivered and processed webhook, active cycle, and the same single payment in typein. A refunded authorization is insufficient.
- [ ] In a separate controlled Test subscription, simulate Failure. Confirm Pending, payment attention, three-day grace from first delinquency and recovery on a successful charge. Check retries do not extend grace. Verify expired grace blocks paid operations on a naturally elapsed case or use the isolated clock regression. Never change shared dates. Check end-of-cycle cancellation, access until period end and resubscribe once eligible. Save each result separately.
- [ ] **Live only after explicit spend approval.** Check Live plan and enabled webhook at `https://api.typein.co/api/v1/webhooks/razorpay`. From production Billing complete **one** authorized ₹1,999 cycle. If a trial only authorizes the mandate, record the future date and wait. Verify capture, active status and matching payment history. Cancel in typein, verify renewal is disabled in Razorpay and paid access remains through period end.

**Investigation • ticket 22448753.** The supplied Test screenshots show a ₹5 authorization refunded, then a failed ₹1,499 attempt at `card_mandate_notification_creation` with `card_mandate_current_cycle_allowed_debit_exceeds`. The January 17 scheduled start was later than the December 19 manual Test charge. Ask support about this precise sequence using the subscription ID privately, not the plan ID. The [subscription creation path](https://razorpay.com/docs/api/payments/subscriptions/create-subscription/) uses one monthly unit, validates the plan, and passes a future `start_at` when more than five minutes of trial remain. The app creates or reuses a subscription and verifies webhooks. The inspected code does not issue the Dashboard test debit. Timing is a lead for support. No root cause or successful capture is established. Keep existing expiries and hold the live test until Test success.

Billing result / time / evidence ______

### WhatsApp and email

- [ ] Confirm the correct Meta app, number, business account, published state, production webhook `/api/v1/webhooks/whatsapp`, messages subscription and working verification. Confirm all six previously approved names, languages and parameter order. Use a consenting test recipient. No new templates.
- [ ] Verify no customer WhatsApp for unchecked consent. With opt-in, create a hold, claim it and verify owner alert and **no** customer confirmation. Owner verifies actual UPI receipt. Confirm one booking confirmation and its delivery receipt. Check reschedule, customer cancellation and business cancellation on separate bookings, plus owner new/changed notifications. Compare the business name, teacher, amount and destination where applicable. Confirm separate owner alert phone and absence of cross-business details.
- [ ] From a controlled phone send two inbound messages in a row, then another before 24 hours. Expect one generic redirect to Call or WhatsApp on the business page. No reply to delivery updates, echoes or expired messages. After 24 hours, a new eligible inbound message can receive one new reply. Verify the contact action reaches the business. See [WhatsApp Business policy](https://business.whatsapp.com/policy/). The rolling one-reply cap is a typein rule.
- [ ] Verify Resend sender domain and owner mailbox. Request one password reset, use it privately and check the old link cannot be reused. Verify controlled owner alert fallback on a safe staging send failure without damaging live credentials. Check acceptance and actual inbox separately per [Resend](https://resend.com/guides/email/deliverability/delivered-but-not-received).
- [ ] Confirm one scheduled Railway job with command `python -m app.jobs.trial_reminders`. Keep delivery off until the owner approves, require `TRIAL_REMINDER_TEST_RECIPIENT` in staging and check `TRIAL_REMINDER_DELIVERY_ENABLED` explicitly. Verify 3 days before, 1 day before and expiry once each. Repeated runs must not duplicate. Use naturally due controlled recipients. Scheduling and inbox receipt require their own evidence.

WhatsApp result / time / evidence ______ Email result / time / evidence ______

### Real devices

- [ ] Open a real store from each in-app browser. Complete a Turnstile challenge and verify the returned date, teacher, service, price and availability. Check optional intake and note. Confirm a second customer cannot take the last seat.
- [ ] For each cell use a separate controlled booking. Verify the payee and exact amount, try UPI handoff then QR download/import or copy fallback on the same phone. Return, enter the UTR if available, claim and verify pending review. Only the owner checks the receiving account. Verify final confirmation and an offline balance. If an app cannot import, record the limitation and prove the alternative. No duplicate payments.
- [ ] Independently check an unpaid 15-minute online hold and a 30-minute manual hold, a rejected claim with immediate release, a late payment remaining closed for refund review, consented retained advance versus business refund due, and cancellation/rescheduling either side of cutoff. Copy a second private link privately and verify both links work.

| Browser | GPay | PhonePe | Paytm | Device, OS, time and evidence |
| --- | --- | --- | --- | --- |
| Instagram | [ ] | [ ] | [ ] | |
| WhatsApp | [ ] | [ ] | [ ] | |

- [ ] Verify one scrubbed Sentry event, backup retention and isolated restore, required credential rotation, and the incident steps in [the pilot runbook](PILOT_ONBOARDING_RUNBOOK.md). Record unresolved issues before pilot admission.

Owner decision ______ Date ______ Evidence ______
