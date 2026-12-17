# typein MVP owner release handoff

**Recovery correction, 17 December:** the first full-local run at `3c59a26` failed 0/38.
Its container/data must remain untouched. The original local-target/cleanup commands below are historical;
do not run them against the preserved failed target. Use [full-local-recovery.md](full-local-recovery.md)
for the new exact-SHA approval checkpoint, separate guarded target and safe diagnostics.

17 December 2026, Asia/Calcutta. Repository: `Vinayachandran1709/take-india`.
Feature worktree: `C:\Users\vinayachandran\Documents\Codex\typein-v1-mvp`, branch `codex/v1-mvp`.
The canonical acceptance matrix and dated evidence remain in
`C:\Github_folder\take-india\docs\MVP_PROGRESS.md` and `LIVE_AUDIT_STATE.md`.
This file is the execution handoff, not a second progress tracker.

No push, deployment, migration application, provider mutation, real send or financial action was performed.
The preserved P1 candidate is `v1-integration@2b8f842f5d414511ad9e43815b1190769d5f7d50` in
`C:\Github folder\take-india-v1-integration`. Its accepted SQL checksum remains
`C3D4F3BBAA036032923D3DDF0EE725D247DA624FC53B67D490EF68472B7CD9B4`.
Its successful owner upgrade/downgrade/re-upgrade/cleanup rehearsal is retained; do not repeat it.

## First owner action: review and initialize the disposable full-local target

The new feature migrations are **not covered by the P1 SQL acceptance**. Review the six individual
upgrade/downgrade previews and notes in `docs/migrations/`. There is one head:
`c82a6d91e5f0 -> f02a8b6d4c11 -> 03c7d9e21a60 -> 7a41f0d62b33 -> d6f8a2c071bb -> 8c4a0e71d925 -> 9e72b1a430c6`.

| Review file | Intended use | SHA-256 |
| --- | --- | --- |
| `mvp_disposable_full_schema.sql` | Fresh, empty, dedicated local database only; base through head | `9CDFED0173DA15190885C91AD8F3453C6D4E00C00A49AA78F7E80D1857481223` |
| `mvp_feature_downgrade.sql` | Empty local rehearsal only; head back to the already integrated WhatsApp baseline | `6407A14EE958D1FB531115D46A87B3DBC4E569DC2241B161DB2E6D002D1A3FF0` |
| `mvp_from_integrated_whatsapp.sql` | Reviewed six-revision transition, exactly from `c82a6d91e5f0` | `E880907615A2E1595A1DFC923B9E6B871FA41633EE75E2BC4F68DD46436E7C95` |

Agents do not apply these files, including locally. The owner performs the following **only after SQL review**.
Use a clean Windows CMD process without inherited database/provider credentials. Docker Desktop must be local.
PostgreSQL 18 matches the freshly checked Neon project major version; the historical P1 rehearsal used 16.
Do not point the full-local runner or the full-schema file at staging, production or waitlist.

```bat
cd /d "C:\Users\vinayachandran\Documents\Codex\typein-v1-mvp"
certutil -hashfile "docs\migrations\mvp_disposable_full_schema.sql" SHA256
docker pull postgres:18
docker run --rm --name typein-mvp-e2e --label typein.disposable=mvp-e2e -p 127.0.0.1:54329:5432 -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_USER=typein_e2e -e POSTGRES_DB=typein_mvp_e2e -d postgres:18
```

Copy the **new** full 64-character container ID printed by that successful creation command. Stop if creation failed;
do not substitute another container. This database uses local test-only trust authentication and contains no real data.
Set the following task variable to that exact ID, then wait for `pg_isready` to report accepting connections:

```bat
set "TYPEIN_E2E_CONTAINER_ID=PASTE_THE_NEW_64_CHARACTER_ID"
docker exec "%TYPEIN_E2E_CONTAINER_ID%" pg_isready -U typein_e2e -d typein_mvp_e2e
node e2e\local-target.cjs check-empty "%TYPEIN_E2E_CONTAINER_ID%" && docker exec -i "%TYPEIN_E2E_CONTAINER_ID%" psql -X -U typein_e2e -d typein_mvp_e2e -v ON_ERROR_STOP=1 < "docs\migrations\mvp_disposable_full_schema.sql"
```

The preflight must print `FULL_LOCAL_EMPTY_TARGET=PASS`. It verifies a local Docker engine, exact container label/name,
loopback port, PostgreSQL 18, database/user and empty public schema before that owner application.
The SQL is transactional and psql stops on error. If anything fails, keep the non-secret failure stage and inspect;
do not stamp, retry blindly or try another database.

Before inserting test data, rehearse just the **new feature** downgrade/re-upgrade on this same empty local target:

```bat
docker exec -i "%TYPEIN_E2E_CONTAINER_ID%" psql -X -U typein_e2e -d typein_mvp_e2e -v ON_ERROR_STOP=1 < "docs\migrations\mvp_feature_downgrade.sql"
docker exec -i "%TYPEIN_E2E_CONTAINER_ID%" psql -X -U typein_e2e -d typein_mvp_e2e -v ON_ERROR_STOP=1 < "docs\migrations\mvp_from_integrated_whatsapp.sql"
docker exec "%TYPEIN_E2E_CONTAINER_ID%" psql -X -U typein_e2e -d typein_mvp_e2e -tA -c "SELECT version_num FROM alembic_version ORDER BY version_num"
```

The downgrade must end at `c82a6d91e5f0`; re-upgrade must end with **one row, `9e72b1a430c6`**.
These are not live rollback instructions. Downgrades deliberately refuse feature/security/payment history.
After failure, stop rather than running the next command. Retain safe rehearsal evidence separately from test results.

Only after review, successful initialization/rehearsal and a clean reviewed commit, the owner can record the exact
synthetic-write authorization, or reply with the ID and authorize the agent to record/run it:

```bat
node e2e\local-target.cjs authorize "%TYPEIN_E2E_CONTAINER_ID%" 9CDFED0173DA15190885C91AD8F3453C6D4E00C00A49AA78F7E80D1857481223
```

This records only container/database/port, reviewed code SHA and schema hash in ignored `work/full-local-approval.json`.
It neither applies schema nor supplies credentials. Any code/schema drift invalidates it. Parent runner and API startup
require an empty database; test workers revalidate its exact identity/schema. The harness leaves its synthetic data in
that container for failure review. A new run needs an empty reviewed target; no automatic database cleanup/reset occurs.

## Run the prepared checks

The existing Python environment and isolated `work/python-deps` were used in this session. If preparing a different
machine, install `backend/requirements.txt` into a dedicated local virtual environment first; do not load environment files.
The isolated Playwright dependency is installed with the existing guarded installer. Installed Chrome is required.
Firefox/WebKit were not installed in the inspected browser cache and are not claimed tested. Pixel7 emulation is not a
physical UPI/Safari test. Test-only scripts do not belong to production build artifacts.

```bat
cd /d "C:\Users\vinayachandran\Documents\Codex\typein-v1-mvp"
set "TYPEIN_E2E_PYTHON=C:\Github_folder\take-india\backend\.venv\Scripts\python.exe"
node --test e2e\target.test.cjs e2e\request-guard.test.mjs scripts\check_frontend_release.test.cjs
node e2e\prepare.cjs
node e2e\run.cjs mocked
node e2e\run.cjs full
```

`prepare` builds the isolated loopback test surfaces with environment-file access blocked. Do not deploy its prebuilt
artifacts. `mocked` never opens a database. `full` refuses before fixture imports/writes without the exact authorization
and owner-initialized schema. Full mode uses the real application auth/onboarding/booking/billing APIs and PostgreSQL.
Only external WhatsApp/Razorpay/Resend/Turnstile clients/scripts and the clock are doubled. One tightly scoped,
synthetic historical-policy fixture prepares a legacy conflict that new APIs intentionally cannot create; its subsequent
owner transition uses the real API. It is not shipped in the API container. There is no production test-send/auth bypass.

Nineteen full scenarios run on two browser projects (38 checks): all six types signup-to-link/mobile booking; real
last-seat/demo/token replay races; hold/claim/receipt/expiry; before/exact/after cutoff and owner attestation; all five
exceptions, overlap/stale preview/idempotence; manual/attendance/customer/export/tenant isolation; all six notification
triggers, raw signatures/status order/dedupe/fallback; trial/paid lifecycle/grace/recovery/cancel/resubscribe; cookies,
refresh replay, CSRF/reset/logout; burst limits/reminder ledger/SEO; slug races/draft privacy and legacy-policy choice.
No test retries or skips are configured. Fixtures, signed synthetic webhooks and trial jobs **must never target shared
staging/production**. Outbound destinations, redirects, database identity and inherited credential names are guarded.

Evidence is in `work/browser-mocked/results.json|html` and `work/browser-full/results.json|html`.
Full results bind the approved commit/schema/container and withhold assertion/request details. Public synthetic page
screenshots are the only full-mode images. Cookies, reset/manage tokens, headers, raw provider payloads, traces and videos
are not saved. Provider doubles do not prove real delivery or real billing. Syntax/pure-guard checks are not a full-run PASS.

Keep the container for safe investigation if tests fail. After review, the owner can stop **only this verified disposable
container**; its `--rm` lifecycle removes its temporary container/anonymous storage. No agent cleanup was performed:

```bat
docker stop "%TYPEIN_E2E_CONTAINER_ID%"
```

## Push gates and staging application/deployment

The P1 push remains separately approval-gated and **NOT EXECUTED**:

```bat
git -C "C:\Github folder\take-india-v1-integration" push origin 2b8f842f5d414511ad9e43815b1190769d5f7d50:refs/heads/v1-integration
```

First resolve these unavailable trigger settings in the owner consoles, without pasting secrets:

1. GitHub repository Settings: external push webhooks, installed GitHub Apps and deployment integrations; whether either
   candidate branch would cause an automatic action. Repository workflow/hooks inspection did not establish external rules.
2. Railway project `take-india`: PR/ephemeral/custom environment rules and automatic source deployment effects. Fresh metadata
   shows staging `typein-v1-api` tracks `codex/railway-migration`, one replica, no staged changes; that alone does not establish PR rules.
3. Vercel projects `take-india-dashboard`, `take-india-storefront`, `typein-landing`: effective production branch, automatic previews,
   custom-environment branches and ignored-build command. Feature-branch pushes may create previews. Inspect each project.

Report effects, then give separate approval for the exact SHA/destination. The MVP feature branch needs its **own** reviewed
SHA-pinned, explicit destination push proposal, with the same checks; no force push/main merge. Source/default P1 upstream
must not determine the push target. P1 completes at its approved verified push, before staging deployment.

The owner separately confirms the private mapping of Railway project `4c4826a8-0f8d-4ca3-8414-9f0cec36fed7`, staging environment
`f995342c-d25e-4167-b926-18a59712c17e`, API service `04aa0697-24aa-4a9f-a6f2-16aff7916a42`, to Neon staging branch
`typein-v1-staging` / `br-old-recipe-ax2f0gli` in project `lingering-pond-95020638`. Names alone do not prove mapping.
The last database revision check was historical `a81d7e4c902b`; do not treat it as fresh. New metadata reports the branch archived.
Use the existing read-only staging probe first. An unknown/multiple revision or unexpected object stops migration; never stamp/repair.

If still at `a81d7e4c902b`, the accepted P1 helper/rehearsal applies only its `c82a6d91e5f0` transition, owner-run from the preserved
candidate. Then, after the **new** SQL review/rehearsal and all38 full-local checks pass for the exact feature commit, the following
owner-run helper permits only the `c82a6d91e5f0 -> 9e72b1a430c6` transition. Replace the reviewed SHA with the final approved SHA;
the helper checks it, a clean worktree, SQL checksum, current full-result evidence, Railway identities, direct target and schema.
It will refuse while those gates are missing. This is a future owner action, **not authorization for the agent**:

```bat
cd /d "C:\Users\vinayachandran\Documents\Codex\typein-v1-mvp\backend"
railway run --project 4c4826a8-0f8d-4ca3-8414-9f0cec36fed7 --environment f995342c-d25e-4167-b926-18a59712c17e --service 04aa0697-24aa-4a9f-a6f2-16aff7916a42 --no-local -- "%TYPEIN_E2E_PYTHON%" -m scripts.apply_mvp_staging --apply --sql-reviewed --feature-rehearsal-passed --staging-mapping-confirmed --reviewed-commit OWNER_REVIEWED_FEATURE_SHA --sql-sha256 E880907615A2E1595A1DFC923B9E6B871FA41633EE75E2BC4F68DD46436E7C95
```

Only safe `MVP_STAGING_MIGRATION=...` output is needed. On failure inspect state before any retry; do not downgrade live data.
The owner then deploys the reviewed commit to **staging** deliberately; pushing alone is not deployment approval. Verify deployed
SHA, one schema head, `/health`, `/ready`, routing and private configuration. Test-mode frontend must point to the intended staging
API, and its cookie/Turnstile hosts must be reviewed. Third-party cookie blocking can affect unrelated preview domains.
Standard frontend build guards refuse wrong/missing API origins and backend secret names before bundler environment loading.
Do not switch production/main/domains to fix the historical dashboard source/deep-link mismatch implicitly.

## Private configuration and provider proof

Service variable values were not retrieved. The connector's variable-list API can return plaintext with some credentials,
so it was not used. Treat current runtime presence as **unverified** until a guaranteed names-only check or owner check.
Required names against current source:

- Backend/database/auth: `DATABASE_URL`, `DIRECT_DATABASE_URL`, `ENVIRONMENT`, `PUBLIC_API_URL`, `PUBLIC_STOREFRONT_URL`,
  `PUBLIC_DASHBOARD_URL`, `CORS_ORIGINS`, `JWT_SECRET_KEY`, `AUTH_COOKIE_DOMAIN`, `AUTH_COOKIE_SAMESITE`, `APP_REVISION`.
- WhatsApp: `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_API_TOKEN`, `WHATSAPP_API_VERSION`,
  `WHATSAPP_APP_SECRET`, `WHATSAPP_WEBHOOK_VERIFY_TOKEN`, `WHATSAPP_BOOKING_CONFIRMATION_TEMPLATE`,
  `WHATSAPP_RESCHEDULE_CONFIRMATION_TEMPLATE`, `WHATSAPP_BOOKING_CANCELLED_TEMPLATE`,
  `WHATSAPP_BOOKING_CANCELLED_BY_BUSINESS_TEMPLATE`, `WHATSAPP_OWNER_NEW_BOOKING_TEMPLATE`, `WHATSAPP_OWNER_BOOKING_CHANGED_TEMPLATE`.
  The six approved source defaults need no override. Generic `META_APP_SECRET`/`META_WEBHOOK_VERIFY_TOKEN` remain separate.
- Existing email/job: `RESEND_API_KEY`, `EMAIL_FROM`, `TRIAL_REMINDER_DELIVERY_ENABLED`, `TRIAL_REMINDER_TEST_RECIPIENT`.
  Cadence is three days/one day/expiry; use the existing job/ledger. Owner activates scheduling/delivery separately.
- Billing: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_PLAN_ID`, `RAZORPAY_WEBHOOK_SECRET`,
  `BILLING_TRIAL_DAYS`, `BILLING_PLAN_AMOUNT_PAISE`, `BILLING_GRACE_DAYS`, `BILLING_TOTAL_COUNT`.
- Verification/monitoring: backend `TURNSTILE_SECRET_KEY`, `SENTRY_DSN`; storefront public `NEXT_PUBLIC_TURNSTILE_SITE_KEY`,
  `NEXT_PUBLIC_API_URL`; dashboard public `VITE_API_URL`. Backend credentials must never enter frontend variables/bundles.

The production names-only, non-connecting diagnostic is `python -m scripts.check_v1_runtime` from backend, in an already privately
configured production V1 process. Do not use the production waitlist service. The read-only plan diagnostic is
`python -m scripts.check_razorpay`; source uses environment only and emits mode/match/pass-fail, not provider bodies.
No callable Razorpay connector was available in the fresh check. Neither private diagnostic was run by the agent.

Fresh read-only provider evidence on 17 December: the six required templates are Approved/Utility/en on the selected typein
messaging account `3127769814093517`. Separate old testing templates also exist; `testing_one` is Marketing, outside the six
source defaults. No edits/resubmissions were made. Resend `typein.co` is verified, sending enabled, click/open tracking off.
These are metadata, not real delivery evidence.

For P2, the owner verifies the sender/account discrepancy in Meta UI: intended sender `+91 88255 05430` and the six templates
must belong to that same typein messaging account. Verify approved display name/website identity, INR/card, profile description,
website/email/category/logo, private permanent credentials, app icon/privacy/terms/category and App Live. Configure the staging
callback `https://typein-v1-api-staging.up.railway.app/api/v1/webhooks/whatsapp`, matching verify token and `messages` subscription;
check existing subscriptions before adding one. Keep `/api/v1/webhooks/meta` separate. Enable Facebook two-factor authentication privately.
No claim is made that development mode universally prevents every event.

Only after deployed schema/config/callback verification, authorize **one** reviewed application-path message: actual sender,
owner-confirmed recipient (never inferred), approved template/language and non-sensitive resolved content. Use existing app logging
with one attempt and no extra owner/customer/fallback sends; do not use a direct MCP send to claim integration proof. API acceptance
is not delivery: reconcile message_log, signed webhook status and owner receipt. Inspect uncertain state before any retry. Further
template/fallback/physical-UPI tests need their own bounded recipient/content/count authorization, including automatic owner alerts.

P3 owner Test Mode proof remains authorization, immediate-start first monthly charge/payment history, duplicates, failure/halt/grace/
recovery, precharge cancellation/resubscription and paid cancellation. Use an actual approved expired-trial test merchant; do not edit
shared trial rows, shorten the product trial or assume a generic test UPI ID works with subscription Checkout. Synthetic 38-case
provider doubles do not replace Razorpay-delivered Test Mode evidence.

## Production and pilot gates

Fresh Railway inventory still has only staging V1 and production waitlist. No production V1 service was found in this project.
Owner provisions/verifies a separate production V1 API/database and approves the exact source/SQL/configuration/deployment/domain
change. Production frontend/API must identify the reviewed commit and schema; correct dashboard billing/demo deep links through
that approved path. CORS is restricted to the approved storefront/dashboard origins. One API worker/replica is required for the
existing process-local limits; no Redis/queue platform was added.

Neon project metadata reports PostgreSQL 18 and 21,600-second (six-hour) history retention; snapshot list and staging automatic
schedule are empty. That does not prove a restore worked. Owner verifies the production target's actual recovery window, accepts
or changes it privately, and performs a practical isolated restore drill before claiming recovery readiness. Prefer recovery into
a separate branch for inspection; never overwrite a live branch as routine rollback. Preserve bookings while rolling back code;
the new downgrade guards intentionally refuse live feature/security history.

Sentry is API-only, disabled without private configuration and in test/development. Its SDK uses no automatic integrations,
traces/profiles/breadcrumbs or request/identity/locals/source data; a final allowlist strips payloads, URLs and exception text.
Memory-transport tests prove sanitization, not that production Sentry receives. Owner configures/verifies a separately approved safe
event. HTTP access logs are disabled to protect opaque URLs/verification queries; inspect platform log retention privately too.

Then owner verifies separate Live billing keys/plan/webhook and approved checkout domain, passes the plan diagnostic, and separately
authorizes/operates one INR 1,499 charge, active state/payment record and cancellation evidence. No automatic refunds or financial
actions. Finish real WhatsApp/fallback inbox tests, GPay/PhonePe/Paytm on physical phones, relevant physical/mobile browser checks,
Search Console/legal/operator/support checks and private rotation attestation. Do not paste keys or screenshots containing them.

Finally, five real pilot businesses must sign up/publish/book and receive the agreed notification path, with consent. Local synthetic
merchants are not pilot evidence. No invitations/emails/DMs have been sent. `SIGNUP_ENABLED` remains false; public launch activation
needs explicit owner approval after these gates. Styling/image-URL controls remain; video and direct uploads are explicitly deferred.
Stop building when the canonical Section10 pilot gate is evidenced; no post-launch feature expansion.

## Source review locations

- Booking/owner operations: `backend/app/api/v1/operations.py`, `confirmed_bookings.py`, `manage.py`,
  `backend/app/services/booking_service.py`, `booking_changes.py`, `change_policy.py`, `upi.py`, `calendar_export.py`.
- Exceptions/demos: `backend/app/api/v1/schedule_exceptions.py`, `backend/app/services/schedule_exceptions.py`,
  model and additive revision files. UI: `dashboard/src/components/ScheduleExceptions.tsx` and bookings/services/schedules pages.
- Sessions/onboarding/reset: `backend/app/api/v1/auth.py`, `auth_sessions.py`, `onboarding.py`,
  `backend/app/services/session_service.py`, `dashboard/src/components/SessionProvider.tsx`, onboarding/recovery pages.
- Storefront: `storefront/src/app/[slug]`, booking/payment/manage/header/business/timetable/verification components,
  `storefront/src/lib/merchant-page.ts`, sitemap/robots/shipping page. Settings keep public image URLs; no uploads.
- Safety: `backend/app/services/turnstile.py`, `email_service.py`, `backend/app/core/observability.py`, `runtime_readiness.py`,
  `backend/Dockerfile`, frontend `check_release.cjs` files, owner migration/diagnostic scripts and focused unit tests.
- QA: `e2e/run.cjs`, `local-target.cjs`, `full-server.py`, `full/journeys.spec.mjs`, pure guard tests and safe reporter.

Official contracts checked: [Cloudflare Siteverify](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/),
[Resend](https://resend.com/docs/api-reference/emails/send-email), [Sentry privacy options](https://docs.sentry.io/platforms/python/configuration/options/),
[Railway headers](https://docs.railway.com/networking/public-networking/specs-and-limits) on 17 December; Meta/Razorpay references in
the earlier 16 December close-out evidence. Dependencies added only where necessary: qrcode 8.3 for local QR generation,
sentry-sdk 2.78.0 for requested monitoring, and isolated test-only Playwright 1.66.0. No identity/storage/queue/provider platform was added.
