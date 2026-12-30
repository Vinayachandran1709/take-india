> **Old, do not use.** This file is history. Use [CLAUDE.md](../CLAUDE.md) and [README.md](../README.md).

# P1-P3 close-out: owner handoff

Provider evidence checked 15 December 2026; local follow-up 16 December 2026
(Asia/Calcutta). Implementation worktree:
`C:\Github folder\take-india-v1-integration`, branch `v1-integration`.
Canonical records remain in `C:\Github_folder\take-india\docs\MVP_PROGRESS.md`
and `LIVE_AUDIT_STATE.md`; those worktrees are different. No account setting,
migration, deployment, push, real message or financial action was performed by the agent.

Local fix commits: `b812338` (WhatsApp receipt order/controlled dispatch and
notification regressions), `b247256` (billing plan reuse, safe diagnostic and
lifecycle regressions). The handoff/owner-only helper is committed separately.

## Current readiness

| Gate | Evidence / remaining action |
| --- | --- |
| Local code | Existing integration retained; receipt ordering and reused billing-plan response checks fixed; plan diagnostic now fails its exit code safely. |
| Checks | Ruff; 142 database-free backend tests including Windows runner and constraint-rendering regressions; dashboard lint/type/build and storefront lint/build previously passed and are unchanged. |
| Owner SQL/rehearsal | Owner's latest 16 December run passes prerequisites, preflight, baseline, seed, upgrade, downgrade, re-upgrade and temporary-container cleanup. Rehearsal gate satisfied; acceptance of corrected SQL preview remains pending. |
| Pushed branch | Not pushed; prior no-push restriction still applies. Upstream currently points at Railway's branch. |
| Deployed commit | Railway staging still `codex/railway-migration@ad3be89`, `/backend`; no staged changes. |
| Applied schema | Exact Neon staging branch has one row `a81d7e4c902b`; new WhatsApp objects absent. Railway-to-Neon private mapping still needs owner confirmation. |
| Configuration | Four Razorpay names and four existing BILLING names present; WhatsApp/fallback names absent. Values/mode remain unverified. |
| Webhook | Account already subscribed to typein app; callback absent, zero fields. App not Live. |
| Real delivery | None in this task; recipient and exact-send authorization outstanding. |
| Test Mode billing | Historical provider authentication/precharge cancellation only; new local lifecycle checks are mocked. Fresh plan check/charge/activation/history/cycle walkthrough remain owner-run. |
| Live billing | Production environment contains only the waitlist service. No verified production V1 service; P3 Live gate remains unavailable. |

P1 **PARTIAL** until reviewed-SQL/checks/push gates are met; stop P1 before
deployment. P2 **PARTIAL** until private settings, App Live, verified callback
and one delivered/logged owner message. P3 **PARTIAL** until the exact Test
Mode and Live evidence in handoff Section 10 exists. This document adds no
P4-P13 product scope.

## Validation and source findings

- One head: `c82a6d91e5f0`, parent `a81d7e4c902b`. Existing revision files
  unchanged. The [SQL preview](migrations/c82a6d91e5f0_whatsapp_preview.sql) now
  uses the same metadata naming convention as online execution. Constraint
  labels corrected; columns, checks, FK semantics and migration chain unchanged.
  Preview SHA-256: `C3D4F3BBAA036032923D3DDF0EE725D247DA624FC53B67D490EF68472B7CD9B4`.
  Owner must review this corrected preview before accepting it.
- `uq_booking_id_merchant` exists in the preceding migration and on the scoped
  staging branch; it supports the new tenant-composite message-log foreign key.
  Consent is nullable/no default; existing bookings are not opted in. The
  WhatsApp inbox is separate; downgrade does not remove the earlier Meta inbox.
- Tests covered post-commit notifications/lookup failure, customer consent on
  booking/cancel/reschedule, owner fallback, bounded retries, one-attempt
  dispatch, raw signatures, receipt deduplication/order and log failure isolation.
  Receipt-row locking is asserted in mocked SQL; actual concurrency still
  requires separately authorized disposable verification.
- Billing coverage includes trial/grace boundaries, future versus immediate
  start, server-selected plan, transitional Checkout, ownership/plan/quantity/
  amount/currency rejection, duplicate event/payment handling, stale events,
  failure/halt/recovery, precharge cancellation/resubscription and paid-cycle
  cancellation. Locked merchant setup rejects; customer management remains
  independent of billing. No grace/reminder/auth product changes were made.
- The `unit_tests/test_waitlist.py` module contains real SQLite fixtures. An
  added connection guard stopped them before connection; the entire module was
  excluded from the final strictly database-free run. The PostgreSQL fixture
  suite under `backend/tests` was never collected. Historical “146 DB-free”
  evidence is not the definition of this run. Assertions were preserved.
- Tests used an isolated environment with environment-file loading disabled,
  no inherited provider/database credentials and real connections blocked.
  Vite used `envDir:false`; Next builds had a preload that refuses `.env*`
  reads, including workers. No dependencies were installed or changed.
- Production dashboard still serves `main@7665bcf`; `/demo` and
  `/dashboard/billing` freshly return HTTP 404. No integration preview exists.
  Correct local source/build includes Billing, Demo and `dashboard/vercel.json`
  SPA rewrites. Do not use the production alias as this phase's test surface.
  Direct Railway health HTTP requests were inaccessible from this environment;
  provider SUCCESS is deployment evidence, not a fresh health proof.

## Owner checklist, in order

### 1. Rehearsal passed; accept the corrected SQL

**Latest 16 December result:** owner supplied all phase PASS lines plus
`REHEARSAL complete; temporary container removed`. The disposable rehearsal
is successful. No rerun is required for the unchanged reviewed code. This is
owner-run local evidence; no staging revision/deployment change is implied.
The previous failed attempt's exact cause was not recovered; do not infer one
from the later success. The older failure notes below are historical.

Next: owner reviews and explicitly accepts the corrected SQL preview linked
above. Then verify automatic deployment triggers and obtain exact-branch push
approval. Rehearsal output alone does not grant SQL acceptance or push permission.

16 December follow-up: the owner ran the helper and reported prerequisites and
fresh-container preflight PASS, then baseline migration exit `-1`. A nonconnecting
reproduction confirmed the native child ignored PowerShell's `Push-Location` and
Alembic could not find its configuration. The runner now explicitly sets its
working directory. The regression failed before the fix and passes afterwards;
the same runner now resolves the single head in offline metadata mode. No actual
migration was run by the agent and no baseline/WhatsApp migration was changed.
At that historical point the full rehearsal was unverified; the latest result
above supersedes that blocker.

Later 16 December owner output confirms baseline and seed now PASS, followed by
WhatsApp upgrade exit 1. That error's cause remains unknown because raw stderr
was withheld. The helper now prints only an allowlisted `category=...` label;
it never exposes error text, SQL or local credentials. Rerun and share just the
REHEARSAL lines, including that category if it fails. Do not guess, stamp,
repair, or apply anything to staging on this evidence.

An independent SQL-rendering regression also found that online metadata applies
the naming convention to explicitly named CHECK constraints, while the old
offline preview and probe expected different names. The probe now checks the
actual rendered names without dropping any constraint assertions. Offline
rendering uses the same metadata; the corrected preview matches it. This would
have blocked a later verification phase but is **not established as the cause**
of the current upgrade failure. Revision contents were not edited.

The following commands are retained for reference; they have now passed in the
owner's environment and need not be repeated for the unchanged code.
In **Windows CMD**:

```bat
cd /d "C:\Github folder\take-india-v1-integration"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "backend\scripts\rehearse_whatsapp_migration.ps1" -CheckPrerequisitesOnly
```

Only after prerequisites pass:

```bat
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "backend\scripts\rehearse_whatsapp_migration.ps1"
```

The existing helper creates its own random localhost-only PostgreSQL container,
uses synthetic rows and performs upgrade/downgrade/upgrade only there. Share
only its REHEARSAL PASS/FAILED/completion lines. Every phase must pass, including
preflight, baseline, seed, upgraded, downgraded and reupgraded. Do not run the
downgrade against staging. Script existence or check-only success is not a
successful rehearsal. Confirm SQL acceptance separately.

### 2. Confirm the branch push boundary

The reviewed push, **not executed**, is:

```bat
cd /d "C:\Github folder\take-india-v1-integration"
git push --set-upstream origin v1-integration:refs/heads/v1-integration
```

Do not run until SQL/rehearsal accepted, final checks pass and owner explicitly
lifts no-push for this exact branch. Railway's configured staging branch remains
`codex/railway-migration`; this push does not change that source. Vercel may build
feature-branch previews. Railway PR-environment rules and full Vercel automatic
branch settings were not exposed by the scoped reads. Owner must verify that
this push cannot trigger a prohibited deployment; disable such triggers privately
if needed. Do not force push or push the existing upstream by default.

### 3. Owner applies the staging migration, then deploys the reviewed commit

First privately confirm the service's database references map to Neon project
`lingering-pond-95020638`, branch `typein-v1-staging` / `br-old-recipe-ax2f0gli`.
Do not paste URLs or credentials. Matching names alone is insufficient.

Target Railway project `4c4826a8-0f8d-4ca3-8414-9f0cec36fed7`, staging environment
`f995342c-d25e-4167-b926-18a59712c17e`, service
`04aa0697-24aa-4a9f-a6f2-16aff7916a42` / `typein-v1-api`. Sign in to the Railway
CLI privately if necessary. Installed CLI help confirms the flags below.

After accepting SQL, passing the rehearsal and confirming that mapping, run in CMD:

```bat
cd /d "C:\Github folder\take-india-v1-integration\backend"
railway run --project 4c4826a8-0f8d-4ca3-8414-9f0cec36fed7 --environment f995342c-d25e-4167-b926-18a59712c17e --service 04aa0697-24aa-4a9f-a6f2-16aff7916a42 --no-local -- "C:\Github_folder\take-india\backend\.venv\Scripts\python.exe" -m scripts.apply_whatsapp_staging --apply --sql-reviewed --rehearsal-passed --staging-mapping-confirmed
```

This owner-only helper requires exact Railway identity and staging environment,
reads schema metadata in a read-only transaction before/after, refuses drift,
and upgrades only to `c82a6d91e5f0`. It disables environment files and suppresses
credential-bearing errors. Its refusal paths were unit tested; its actual
application path was **not run** by the agent. Expected safe result:
`STAGING_MIGRATION=PASS revision=c82a6d91e5f0`. On FAILED/UNVERIFIED, stop and
inspect schema before any retry; never stamp, repair, or downgrade staging.

Separate verification using the existing owner-run read-only wrapper:

```bat
cd /d "C:\Github folder\take-india-v1-integration"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "backend\scripts\check_staging_revision.ps1"
```

Share only TARGET_OK and STAGING_REVISION_REPORT. Then owner deploys the exact
reviewed integration commit to the staging service, preserving `/backend`, its
domain and existing entrypoint. Record the prior deployment `47d8dd1f-d107-4861-aeef-b66010855d79`
as recovery reference. Inspect live startup/predeploy settings privately for any
automatic migrations; the repository Dockerfile itself starts Uvicorn only.
Changing a Git source may deploy immediately; do it only after the schema gate.
Afterwards verify the deployed commit and these endpoints:

```bat
curl.exe --fail --silent --show-error https://typein-v1-api-staging.up.railway.app/health
curl.exe --fail --silent --show-error https://typein-v1-api-staging.up.railway.app/ready
```

Both must succeed. No deployment or database revision change is implied by this
handoff. Recheck actual schema/commit before claiming readiness.

### 4. Owner configures WhatsApp privately

Current names-only service inventory (no shared variables returned):

| Names | Current status / instruction |
| --- | --- |
| `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_API_TOKEN`, `WHATSAPP_APP_SECRET`, `WHATSAPP_WEBHOOK_VERIFY_TOKEN` | Absent; owner configures privately after account reconciliation. |
| `WHATSAPP_API_VERSION` | Absent; source defaults to `v26.0`. Do not upgrade merely for novelty. |
| `PUBLIC_STOREFRONT_URL` | Absent; defaults to the public site. For controlled staging bookings, use an owner-reviewed integration storefront surface so its manage links reach the intended API. |
| `WHATSAPP_BOOKING_CONFIRMATION_TEMPLATE`, `WHATSAPP_RESCHEDULE_CONFIRMATION_TEMPLATE`, `WHATSAPP_BOOKING_CANCELLED_TEMPLATE`, `WHATSAPP_BOOKING_CANCELLED_BY_BUSINESS_TEMPLATE`, `WHATSAPP_OWNER_NEW_BOOKING_TEMPLATE`, `WHATSAPP_OWNER_BOOKING_CHANGED_TEMPLATE` | Absent overrides; all six correct names have code defaults. Leave overrides unset unless an actual mismatch requires them. |
| `RESEND_API_KEY`, `EMAIL_FROM` | Absent; existing owner-email fallback needs both. Resend domain verified. |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_PLAN_ID`, `RAZORPAY_WEBHOOK_SECRET` | Present by name only; mode/values/plan check unverified. |
| `BILLING_TRIAL_DAYS`, `BILLING_PLAN_AMOUNT_PAISE`, `BILLING_TOTAL_COUNT`, `BILLING_GRACE_DAYS` | Present by name; private owner configuration must match approved policy. |
| `META_APP_SECRET`, `META_WEBHOOK_VERIFY_TOKEN` | Absent; independent existing `/webhooks/meta` settings, never substitute WhatsApp names. |

Keep every provider secret on the backend; never put it in `VITE_*` or
`NEXT_PUBLIC_*` variables. Setting Railway variables can trigger a restart;
coordinate with the owner deployment above and reverify health.

In Meta's API Setup, confirm the selected typein messaging account and sender
`+91 88255 05430`. Both connector views associate this sender with the intended
messaging account, but report different parent phone-account records. API Setup
and WhatsApp Manager must agree on the displayed sender, intended messaging
account, and six templates. Do not move/re-register a number to guess a fix.
If the UI still disagrees, stop before credentials or sending and reconcile it
with Meta. Only owner-confirmed metadata closes this discrepancy.

Confirm payment card and **INR** in that account; connector proves payment
method presence only. Check separate display-name approval (displayed name is
Typein, which is not approval evidence). Complete sender profile: description
“typein provides booking pages for service businesses.”; website
`https://typein.co`; email `hello@typein.co`; closest software/professional-services
category; existing approved logo. Enable Facebook login 2FA privately if needed.
Do not share passwords, tokens, codes or recovery codes.

Publish existing app `typein` after its actual requirements are satisfied.
Privacy `https://typein.co/privacy` and terms `https://typein.co/terms` returned
200 and include the operator wording. Supply approved icon/category/contact
privately; inspect dashboard requirements rather than inventing extra policy text.
App Live remains the agreed P2 gate; development mode is not proof no events
can ever arrive.

After deployed code/settings are verified, owner configures callback:
`https://typein-v1-api-staging.up.railway.app/api/v1/webhooks/whatsapp`.
Enter the same private verification token on both sides, pass the challenge,
and subscribe `messages`. Account-to-app subscription already exists: do not
duplicate it. Keep the separate `/api/v1/webhooks/meta` endpoint unchanged.
Verify saved callback, successful handshake, app Live and subscription state.

### 5. Authorize exactly one application test message later

No recipient is known or inferred from the sender. Once staging/configuration
gates pass, provide an owner-controlled test merchant/booking and recipient,
then review the exact approved template (`en`), parameter content and sender
before authorizing one send. Use `dispatch_booking_message` with
`max_attempts=1`, no `owner_email`, and one invocation only; this uses the existing
sender/logging path, not a standalone MCP send or a public test endpoint.
Do not create a public booking merely to test: it can enqueue an owner alert too.
The synthetic/owner-controlled record must exist and satisfy the tenant FK;
no real customer record or unapproved fixture mutation may be used.

If the request outcome is ambiguous, inspect its one log/provider reference and
wait for the webhook before considering any separately authorized retry. Never
print manage tokens, raw payloads or signatures. API acceptance, application
sent status, delivered/read webhook and owner receipt confirmation are distinct
evidence. Stop after the single delivered/logged message. Missing owner-cancel,
UPI, class-session and manual-booking triggers remain P4-P8 work.

### 6. Owner verifies Razorpay Test Mode, then retains the Live gate

Read-only plan check, using private Railway-injected environment, in CMD:

```bat
cd /d "C:\Github folder\take-india-v1-integration\backend"
railway run --project 4c4826a8-0f8d-4ca3-8414-9f0cec36fed7 --environment f995342c-d25e-4167-b926-18a59712c17e --service 04aa0697-24aa-4a9f-a6f2-16aff7916a42 --no-local -- "C:\Github_folder\take-india\backend\.venv\Scripts\python.exe" -m scripts.check_razorpay
```

Expected: `key_mode=rzp_test`, presence booleans true,
`mode_matches_environment=True`, `plan_check_http_ok=True`, `plan_matches=True`,
exit code zero. It performs only a plan GET, never loads environment files and
never prints provider response bodies. It was tested with mocked providers;
no private environment/plan call was performed by this agent. Razorpay exposes
no callable tools here. Never run env/printenv/variables commands to obtain values.

Use a reviewed **integration dashboard** preview after an authorized owner
deployment, with SPA deep links verified and backend URL confirmed. Alternatively,
an owner local Vite instance at `http://localhost:5173` can use the explicit
staging URL without environment files:

```bat
cd /d "C:\Github folder\take-india-v1-integration\dashboard"
set VITE_API_URL=https://typein-v1-api-staging.up.railway.app/api/v1
node --input-type=module -e "import {createServer} from 'vite'; const s=await createServer({envDir:false,server:{host:'localhost',port:5173,strictPort:true}}); await s.listen(); s.printUrls();"
```

Owner starts this manually, visits `/dashboard/billing`, and confirms CORS.
Local build/source routing passed; the exact Vite server options above also
served both `/demo` and `/dashboard/billing` with HTTP 200 and the expected SPA
entry, then the server was stopped. No browser payment interaction was run.
Do not repoint `app.typein.co` or deploy production as a shortcut.

Owner-operated Test Mode walkthrough (no agent charges/cancellations):
1. Confirm the existing Test Mode subscription webhook targets the staging
   `/api/v1/webhooks/razorpay`, selects the nine handled subscription events,
   and uses the matching private webhook secret. Keep Live configuration separate.
2. With an owner-approved trial merchant, authorize through the application's
   Checkout using official subscription test-card guidance. Confirm authorization
   does not invent a monthly payment or extend trial; cancel before first charge
   and resubscribe, preserving original trial end.
3. An immediate-start merchant must have a legitimately expired trial. None
   was selected/read in this task. Owner identifies/approves one; otherwise this
   prerequisite remains pending. Never edit staging rows or shorten product trial.
   Complete its Checkout, reconcile activated/charged events, active entitlement
   and one INR 1,499 payment-history row per actual payment.
4. Razorpay currently documents Test Mode **Charge this now**, success/failure
   outcomes and halt after four failures; card tokens allow subsequent debits
   only within three days. Owner may use these controls on the approved Test
   Mode subscription; do not inject replay/mutation scripts into staging. Record
   only events actually delivered. Repeated/late/duplicate/grace cases already
   have mocked evidence; do not relabel it provider-backed or change server time.
5. Verify provider-supported recovery and paid-cycle cancellation/access expiry.
   If a required transition cannot be produced, record the precise limitation
   and retain synthetic coverage separately. No generic UPI test identifier is
   assumed to work with subscription Checkout/QR.

Live gate remains pending: separately verified production V1 API/database;
owner-reviewed/applied schema; separate Live credentials/plan/webhook; approved
Checkout domain; passing Live plan/mode diagnostic; exact owner authorization for
one INR 1,499 charge; provider-active subscription and payment record; owner-run
cancellation evidence. No automatic refund. Creating production belongs to P12
and is not authorized by this close-out task. P3 cannot become COMPLETE yet.

## Official references checked 15 December 2026

- [Meta setup](https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started),
  [webhooks](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview),
  [endpoint requirements](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/create-webhook-endpoint):
  existing app/account setup, HTTPS challenge and raw-body HMAC validation.
- [Resend Python requirements](https://resend.com/docs/send-with-python): API
  credential and verified sending domain; existing HTTP sender retained.
- [Razorpay events](https://razorpay.com/docs/webhooks/subscriptions/),
  [cancellation](https://razorpay.com/docs/api/payments/subscriptions/cancel-subscription/),
  [integration/signature](https://razorpay.com/docs/payments/subscriptions/integration-guide/),
  [raw signatures/idempotency/order](https://razorpay.com/docs/webhooks/validate-test/),
  [Test Mode controls](https://razorpay.com/docs/payments/subscriptions/test/).

Next bounded action: owner accepts the corrected SQL preview. Rehearsal has
passed. Push approval remains separate until deployment
triggers are confirmed. No additional product planning or later-phase work is needed.
