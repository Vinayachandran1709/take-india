> **Old, do not use.** This file is history. Use [CLAUDE.md](../CLAUDE.md) and [README.md](../README.md).

# typein MVP owner release handoff

## 22 December 2026 — reminder operator and production readiness proposal

This section supersedes the historical operations instructions below. The local
`codex/ops-readiness` checkpoint is not published or deployed. The API still runs
`685c662`; dashboard `d8d645f` and storefront `3ae9078` remain accepted staging
surfaces. No new schema, frontend change, dependency, public endpoint, actual email,
cron service, Sentry event or recovery operation is introduced by this preparation.
The canonical tracker owns the final local SHA, actual tests and release decisions.

### Reminder modes and evidence

The existing three-days/one-day/expiry schedule, owner-only notice text, delivery
ledger, per-merchant/ledger row locks and provider idempotency keys are reused.
There are no additional day-20/day-27 notices. The CLI now defaults to read-only
eligibility and forces dotenv loading off before importing database/email modules.
No CLI output contains an inbox, connection string, provider ID or email body.

| Mode | Effect and required evidence |
| --- | --- |
| `--check-config` | Names/presence booleans only; no database or provider call. `ready` means required configuration presence, not valid credentials or delivery. |
| `--dry-run --merchant-slug studio-saanjh` | Read-only eligibility and aggregate ledger health. Zero eligible is correct for the authenticated, past-due Studio account; do not change dates/status to make it eligible. |
| `--send-preview` | Staging only, one selected merchant whose owner inbox must match the privately configured controlled recipient. Reuses ONE selected notice with `[PREVIEW ONLY]` and a timing disclaimer. Does not change trial/subscription/real reminder history or claim real eligibility. |
| `--deliver-due` | Requires the explicit action AND delivery-enabled setting. Staging also requires a merchant scope and matching owner inbox, rechecked under the merchant lock. Production recipients are the actual owners; enabling that path remains a separate owner release decision. |

The preview makes one Resend attempt per invocation with an explicit reusable
preview key. Resend keeps keys for **24 hours**, not indefinitely. Never rerun an
uncertain preview blindly or change its key to force another email. An approved
retry must retain the original payload/key and first inspect receipt/provider
state; after 24 hours a repeated key does not establish deduplication. This preview
has no automatic retry and is never the hourly start command.

Real due-delivery retries retain their existing bounds: at most five ledger
attempts, a one-hour minimum retry delay and the existing two-hour stale-attempt
cutoff. That cutoff is not relaxed. `ledger_sent`, `ledger_failed`,
`manual_recovery_required` and `retry_wait` distinguish previous success, failures,
terminal/stale rows and waiting retries. Failed/manual-recovery rows cause exit 1
even with zero currently eligible merchants. Never reset ledger rows, invent new
keys or resend ambiguous stale deliveries as an automatic recovery procedure.
Configuration/execution refusal exits 2 without credential-bearing errors.
Sessions/engines close on success and failure.

### Native Railway operator execution proposal — no API release needed

Prefer a NEW staging-only ops service so the current API685 and both accepted
frontends stay unchanged. No source is pushed or service created yet. Approve the
exact final ops SHA and this bounded sequence before any external execution.

Target: project `take-india` / `4c4826a8-0f8d-4ca3-8414-9f0cec36fed7`, environment
`staging` / `f995342c-d25e-4167-b926-18a59712c17e`. Proposed new service name:
`typein-v1-reminders-staging`; its actual service ID is returned only when created.
Use the existing `/backend` Dockerfile and pin the source to the reviewed ops SHA.
Do not use the production or waitlist service, and never attach cron to the API.

The native MCP route avoids the previously unavailable SSH authentication path:

1. `create_service` staged in the exact staging environment, then
   `connect_service_source` staged to the returned NEW service ID with repository
   `Vinayachandran1709/take-india`, branch `codex/ops-readiness`, exact approved
   `commitSha`. Never live-connect a source across all environments.
2. `update_service` on that NEW service only: root `/backend`, explicit operator
   start command below, `restartPolicyType=NEVER`, `restartPolicyMaxRetries=0`,
   `cronSchedule=null`, one replica, no public domain/port/HTTP health check or
   pre-deploy migration command. Override the Dockerfile's normal uvicorn CMD;
   this is a terminating job, not another API server.
3. `set_variables` staged on that NEW service: `ENVIRONMENT=staging`,
   `APP_REVISION` equal to the reviewed SHA, `TRIAL_REMINDER_MERCHANT_SLUG=studio-saanjh`,
   `TRIAL_REMINDER_DELIVERY_ENABLED=false`, and these same-environment native refs:
   `DATABASE_URL=${{typein-v1-api.DATABASE_URL}}`,
   `RESEND_API_KEY=${{typein-v1-api.RESEND_API_KEY}}`,
   `EMAIL_FROM=${{typein-v1-api.EMAIL_FROM}}`. Do not list/read/copy their values.
   Owner privately adds the NEW job's `TRIAL_REMINDER_TEST_RECIPIENT`, matching the
   Studio owner login inbox, and later its `SENTRY_DSN` if the probe is approved.
   Do not copy JWT, Razorpay, WhatsApp, encryption or unrelated credentials.
4. Inspect `get_staged_changes`: only the expected NEW staging job, source, flags
   and names; reject unrelated/destructive/shared/managed-database edits. Commit
   the reviewed patch via the separately approved `accept_deploy`. No automatic SQL.

Start with this configuration-only command (plain Python syntax also valid in CMD):

```bat
python -m app.jobs.trial_reminders --check-config
```

Observe the actual initial deployment/run, output and termination. Do not assume a
new service already exists or a deploy/cron automatically ran. Configuration `ready`
is presence only; it does not validate credentials, connect to the database or send.
If missing/invalid, fix only the scoped owner's configuration before any send.

For a read-only eligibility check, stage this command with cron still **null**,
restart **NEVER**, then apply the scoped change and observe completion:

```bat
python -m app.jobs.trial_reminders --dry-run --merchant-slug studio-saanjh
```

`eligible: 0` is expected for authenticated/past-due Studio. Ledger failure/manual
recovery counts must be reviewed. Do not change dates/status or send notices to
other owners to create a success case.

For the ONE separately approved owner-inbox preview only, wait for the previous
run to terminate, then stage this exact command with cron **null** and restart
**NEVER**; review/accept only that expected command change:

```bat
python -m app.jobs.trial_reminders --send-preview --merchant-slug studio-saanjh --preview-kind three_days --preview-key studio-owner-preview-20261222-a
```

Expected: `mode: preview`, `accepted: true`, `due_reminder: false`,
`ledger_changed: false`, safe HTTP status/reference-presence booleans, then exit.
Owner confirms ONE clearly marked preview in their controlled inbox (Resend access
is owner-confirmed available). Provider acceptance is not inbox proof. Do not rerun
an uncertain attempt, regenerate the key or reconfigure a repeating preview job.

After any preview attempt terminates, reset the start command to `--dry-run` with
cron still null before any other configuration/deployment. Any approved one-event
Sentry probe below is another terminating one-off with cron null/restart NEVER;
restore `--dry-run` after it too. A later configuration deploy must not accidentally
run the old preview/probe command. Do not rely on provider idempotency after24h.

### Hourly scheduler proposal — only after safe start-command restoration

After the final dry-run command is restored and its terminating output verified,
review a separate `update_service` changing ONLY the NEW job's `cronSchedule` to
`0 * * * *` UTC (every hour at **:30 IST**). Keep scoped `--dry-run`, delivery false,
restart NEVER/max0 and no HTTP endpoints. Native `run_cron` may run this safe command
manually after approval, but a manual run is not scheduled-run proof. Capture an
actual scheduled invocation's source/output/exit and termination independently.

Railway skips the next run while a prior run remains active. Existing database
row locks/dedupe protect concurrent merchant processing; investigate a stuck job
rather than launching overlapping manual runs. No cron service/run exists yet.

A separate activation would change the start command to `--deliver-due` and flag
true. Studio remains ineligible; a zero-send run proves neither actual due delivery
nor its real ledger mutation. Four other staging candidates must not receive a test
batch. A preview proves template/transport/inbox only; a due notice and cron receipt
need their own authorized eligible scope, without fake dates/new infrastructures.

Production needs a separate explicitly reviewed job, target/schema and delivery
policy; it is not created/enabled here. Choose native refs from verified production
V1 service `546c1a05-8d81-41ca-9ae5-c0cdea80f68a` through the variable picker rather
than guessing its name. Default production to dry-run/delivery false too.

### Sentry and production release gates

Existing API reporting disables automatic integrations, user/request/body/header/
cookie/local-variable collection, breadcrumbs and tracing/profiling. The final
allowlist strips exception text and URLs. Existing memory-transport tests prove
sanitization, not ingestion. Its allowlist also drops environment/release fields,
so do not claim console release filtering is proven merely because SDK initialization
sets them. Use the intended private project, a static exception type and run time.
No new error endpoint or application error should be triggered for the probe.

Owner confirms a Sentry account exists but no project/integration has been completed.
Owner creates a Python/FastAPI project `typein-api` (reuse it if already present),
obtains its DSN privately and sets the NEW staging ops job's `SENTRY_DSN` privately.
Do not run a wizard that replaces the existing custom privacy initialization, enable
PII/traces or reinstall the SDK merely because account setup is pending. Production
has a DSN variable name, not verified project setup/validity or receipt proof.
After private configuration and an explicit one-event approval,
this CMD command is a proposed staging-runtime synthetic probe, **not executed**:

```bat
python -c "import sys; from app.core.config import Settings; from app.core.observability import initialize_error_reporting; import sentry_sdk; s=Settings(_env_file=None); sys.exit(2) if s.environment!='staging' or not s.sentry_dsn else None; initialize_error_reporting(s); Probe=type('TypeinReadinessProbe',(RuntimeError,),{}); event=sentry_sdk.capture_exception(Probe('synthetic')); sentry_sdk.flush(timeout=5); print('SENTRY_QUEUED='+str(bool(event)))"
```

`SENTRY_QUEUED=True` is not delivery. Owner verifies a sanitized
`TypeinReadinessProbe` event at that time in the intended Sentry project. No event
ID, DSN or private payload is printed. Production probing requires its own exact
target approval; never silently relax the staging guard in the command above.

Current production is live on historical code/schema (`2a1bb2a` / `9e72b1a430c6`),
not the latest staging fixes. Its public pricing/terms still show 1499 and privacy
still names Render. The reviewed candidate already has 1999 and Railway copy;
release that candidate coherently with the NEW 1999 Live plan. The latest production
aggregate has zero business accounts/subscription references, so a legacy 1499 Live
mapping is conditional, not a present blocker. Do not change the homepage design/video/GA or silently change
existing subscriptions/history. Razorpay's current Test debit remains blocked by
the mandate-cycle error under ticket22448753; authorization/cancel/resubscribe
passes do not waive captured-payment, failure/recovery or Live billing gates.

Recheck the production revision immediately before owner SQL review. For the
currently verified sole `9e72b1a430c6` base, the existing guarded whole range is
`docs/migrations/pilot_upgrade.sql` **9e -> 10ac00000006**, including its exact
starting/ending version guards in one transaction. The 05 -> 06
`final_inputs_upgrade.sql` is NOT the whole production range. Ops adds no revision
and does not regenerate, accept or apply either SQL file. An advanced, multiple or
unknown production revision requires reconciliation; never stamp. Owner reviews
the whole correct range and recovery point before owner-only application.

Review optional `RAZORPAY_LEGACY_PLAN_ID` and `CREDENTIAL_ENCRYPTION_KEY` (names
absent in the latest read) against actual legacy subscriptions/encrypted data.
Their missing names alone are not startup or launch failures: the production
required-settings guard does not require the encryption field. Legacy plan mapping
is needed only for existing eligible unbound subscriptions; preserve any actual
binding/history. Do not generate or rotate an encryption key blindly. Privately verify
`ALLOW_TEST_DATABASE_RESET=false` and no `TEST_DATABASE_URL`; presence of the first
name alone does not prove its value unsafe. Reuse `scripts.check_v1_runtime` and
`scripts.check_razorpay` with process-only private configuration for the intended
target; do not use `.env` or dump variable maps. Real Live financial actions remain
owner-run with exact approval.

Neon currently has a six-hour PITR window, no snapshot schedule on either verified
branch, and three preserved manual snapshots (one production, two staging).
Snapshots and recovery metadata are not a restore test. Root prepares a separate
isolated-restore proposal with explicit target approval; never overwrite a live
branch or delete backups here. No seven-day backup or restore PASS is claimed.
Prefer forward fixes. Old binaries ignore new cancellation/staff/legacy-plan
policies; code-only rollback to an earlier binary is not safe merely because SQL
was additive. Preserve bookings, money, links and ledger history during recovery.

Owner reports required production credential rotations complete; this is a private
owner attestation, not independent inspection of secrets. No extra rotation/key
regeneration is requested solely to inspect them.

Current launch evidence still separates preview receipt, real due email, cron
execution, Sentry ingestion, isolated restore, GPay credit, provider Test capture
and final production release. Five-business pilot evidence remains explicitly
unverified/deferred per owner; it is not reintroduced as a new current-launch task.

Sources checked 22 December 2026: [Railway cron](https://docs.railway.com/cron-jobs),
[Resend idempotency](https://resend.com/docs/dashboard/emails/idempotency-keys),
[Sentry Python options](https://docs.sentry.io/platforms/python/configuration/options/).

## 22 December 2026 — final input fixes: local verification complete; release pending

Branch `codex/v1-final-input-fixes`, worktree `C:/Users/vinayachandran/Documents/Codex/typein-v1-final-input-fixes`.
The exact tested runtime/test checkpoint is `316c2072e3cfc783567ab0171b2918a15f1f0a75`. A later documentation-only
checkpoint does not relabel the test reports. The canonical tracker records the final documentation HEAD.

| Actual check | Result and provenance |
| --- | --- |
| Real local API/PostgreSQL browser suite | **62/62 passed**, desktop and mobile, exact tested checkpoint above |
| Additional real-local acceptance | **14/14 passed**, separate fresh target, same exact checkpoint |
| Test execution integrity | Attempt 0 throughout; no skips/retries/global errors/result errors/server diagnostics/browser diagnostics; both post-run target guards passed |
| Database-free backend | **353 passed**, including handled-conflict privacy/route/status negatives and escaped DB500 capture |
| Node checks | **33 passed**, plus **2** separate frontend release-guard tests |
| Ruff | Passed |
| Earlier applicable checks | **42** isolated SQLite, **46** PostgreSQL API, **34** mocked browser, **124** release dry-run checks and both frontend lint/type/build checks passed; application/schema/build/API/rehearsal sources are unchanged from `38fc4469c9c4ac84820030dd33fb06a25ef742d9` |
| Local migration rehearsals | Focused 06→05→06 plus maintained full-range rehearsal passed; wrong-start/unsafe-downgrade refusal, inactive recreation/active uniqueness, fractional money and legacy booking/payment/link history preserved |

Consolidated, sanitized evidence: `work/final-input-current-checks.json`. It includes exact code/schema/container/run
identities, SQL and screenshot digests, source-equivalence checks and every retained failed archive.
Full archive: `work/browser-full-history/316c2072e3cfc783567ab0171b2918a15f1f0a75/b16e7a00eb19c506f667b1bc1279198d077cee56eee69aff8e67b9290129a09e`.
Acceptance archive: `work/browser-acceptance-history/316c2072e3cfc783567ab0171b2918a15f1f0a75/2a586440dda5ea7d86933f0d30bdac2f242d06e1a45038efaafcc7167d5897e2`.
Post-run metadata guard proofs: `work/local-runs/<run_id>/after-guard.json` for the two runs in that evidence file.
All four actual synthetic Services/Settings desktop/mobile screenshots were reviewed and preserved in the full archive.
Mobile input coverage includes a 390px viewport; this is Chrome emulation, not physical-device/provider proof.

Recovery fixed test setup/locator/whole-rupee contracts and order-dependent notification assertions. The baseline now
uses the existing automatic safety fixture so unexpected server/browser diagnostics fail the run. Only the known
schedule or merchant-slug uniqueness constraints on their exact allowed write routes with an actual HTTP409 are
classified as handled; unknown constraints/paths/methods/SQL states and HTTP500 remain failures. The slug race still
requires one winner and a RESOURCE_CONFLICT response. Earlier green-but-annotated reports are preserved as historical,
not final diagnostic acceptance. The original mocked desktop timeout and the precise comparison in the older bundled
withdrawal assertion were not retrospectively established; the new order-independent totals/template checks pass.

Single head remains `10ac00000006`. SQL files/hashes and **STAGING ONLY** 05→06 review instructions in the next section
are unchanged. Both migration rehearsals are real earlier executions on this identical SQL; they were not repeated
for harness-only edits. No shared database was changed and no push, deployment, provider setting, real message or
financial action occurred in this task. Protected targets and failed evidence were retained.

Owner-only next gates: review the staging 05→06 SQL against the verified target/recovery point, then separately approve
publication/deployment. Production requires its own current-head/whole-range review; the legacy c82→9e helper is not a
06 migration command. Test and Live ₹1,999 plan creation is owner-reported only. Before the compatible rollout, privately
verify mode-specific `RAZORPAY_PLAN_ID`, `BILLING_PLAN_AMOUNT_PAISE` and `RAZORPAY_LEGACY_PLAN_ID`; preserve existing
₹1,499 subscriptions/history and validate provider events. Real WhatsApp/email/phone/UPI/live-billing checks
remain open. The five-business pilot is UNVERIFIED/DEFERRED by owner decision, not an added current-launch
requirement. No local pass marks P13, P2/P3 or the MVP release complete.

Reproduction record only; unchanged passing checks do not need repeating. Existing guarded Windows CMD commands:

```bat
cd /d "C:\Users\vinayachandran\Documents\Codex\typein-v1-final-input-fixes"
set "TYPEIN_E2E_PYTHON=C:\Github_folder\take-india\backend\.venv\Scripts\python.exe"
node e2e\verified-local.cjs full
node e2e\verified-local.cjs acceptance
```

## 21 December 2026 — final input/policy candidate

Current candidate is `codex/v1-final-input-fixes`, based on staging `86e8051`, in
`C:\Users\vinayachandran\Documents\Codex\typein-v1-final-input-fixes`. This section supersedes
older price/schema instructions below for this candidate; historical evidence is retained.
No publication, shared-schema application, provider change or deployment is authorized by local checks.
Canonical current results and exact commit remain in `C:\Github_folder\take-india\docs\MVP_PROGRESS.md`.

- New subscriptions/resubscriptions: INR 1,999/month (`199900` paise), server selected and provider-plan checked.
  Existing subscriptions retain a bound plan/amount and payment history retains actual captured amounts.
  Razorpay plans cannot be edited/deleted: owner must create separate monthly INR 1,999 Test and Live plans,
  privately configure the corresponding `RAZORPAY_PLAN_ID` and `BILLING_PLAN_AMOUNT_PAISE`, and validate each mode.
  No existing provider subscription is changed. Before rollout, owner verifies the previous INR 1,499 plan
  and privately sets `RAZORPAY_LEGACY_PLAN_ID` for the same mode. Only subscriptions marked pre-existing by
  this migration may bind that legacy plan; missing/unknown mappings fail closed and produce a safe ignored-event
  record. Review unresolved mappings before rollout. Never guess or replace the legacy ID with the new ID.
  Existing `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` and other `BILLING_*` settings
  retain their existing mode/meaning. Do not paste values into chat. Owner-only environment-configured new-plan check:

  ```bat
  cd /d "C:\Users\vinayachandran\Documents\Codex\typein-v1-final-input-fixes\backend"
  "C:\Github_folder\take-india\backend\.venv\Scripts\python.exe" -m scripts.check_razorpay
  ```

- The **STAGING ONLY** review range is `10ac00000005 -> 10ac00000006`. Review
  `docs/migrations/final_inputs_upgrade.sql` (SHA-256 `7528788C8B187806F09AAFDD9B6DC26DD499DCA509212B36D5749F6C914947A6`)
  and `final_inputs_downgrade.sql` (`FFA4E55585D79F47CD4AEABD480B911E9888C1DDA676AD0351350A6F03B1F851`).
  Both assert exactly one expected starting version before DDL and one expected ending head before COMMIT.
  Production was last verified at `9e72b1a430c6`, not at the staging baseline. A fresh owner-authorized read-only
  production head check and review of the whole correct range are required; never apply the staging-only preview there.
  It adds merchant controls/defaults preserving existing behavior, nullable subscription binding and pre-existing-ID
  eligibility; recurring schedule uniqueness applies only to active rows. It does not delete bookings, change stored
  prices/payments or auto-opt anyone into WhatsApp. Downgrade refuses when duplicate inactive history or chosen
  policies/bound subscriptions would be lost. Use a forward fix for live history. Old c82-to9e helpers do not apply here.
  Owner must confirm exact target/current sole head, recovery point and SQL acceptance before any shared application.
  Disposable full-schema SQL is for guarded fresh local tests only; it is not production initialization approval.
  A code-only rollback to `86e8051` is unsafe after enabling the new privacy/cancellation policies: that binary ignores
  those controls. Inactive duplicate history also prevents the old index from being recreated. Prefer a reviewed forward
  fix; do not weaken readiness, clear policies or delete history to force a downgrade.

- Customer cancellation can be disabled independently of the strict reschedule cutoff. Hidden staff are assigned
  internally with existing availability constraints; owner manual bookings retain private eligible staff choices.
  Generic text intake “Anything we should know?” is optional at validation/projection time, preserving past answers and
  other required questions. New money inputs are whole INR; genuine historical fractional money is never rounded.
  Time controls/display use AM/PM; API/DB/JSON-LD/ICS values stay canonical and timezone semantics unchanged.

- Customer WhatsApp permission is obtained through the visible disclosure and affirmative “Confirm booking & WhatsApp
  updates” submission, never from a phone number alone. Manual no-consent bookings and existing opt-outs remain gated.
  Customer private management pages offer “Stop WhatsApp updates for this booking”; owners use “Stop WhatsApp updates”
  on that booking to honor off-platform requests. Both are idempotent and only clear consent. Queue/retry attempts recheck
  persisted permission before sending; a provider request already in flight or a delivered message cannot be recalled.
  Owner operational alerts remain separate. Confirmation/manage links remain, with no confirmation on unverified claims.
  No delivery guarantee or real-message acceptance is inferred from mocks. Only the six existing approved templates are used.

Official contracts checked 21 December 2026: [Razorpay plans](https://razorpay.com/docs/payments/subscriptions/create-plans/),
[Razorpay FAQs](https://razorpay.com/docs/payments/subscriptions/faqs/),
[WhatsApp permission and withdrawal policy](https://whatsappbusiness.com/policy/).

Final acceptance requires exact-SHA browser/PostgreSQL reports, local rehearsal and actual passing checks. Consult the
canonical tracker for the latest evidence; no old release check is relabeled as this candidate's acceptance.
Staging/production/private provider/real-phone/pilot release gates remain separate.

18 December 2026, Asia/Calcutta. Repository: Vinayachandran1709/take-india.
Feature worktree: C:\Users\vinayachandran\Documents\Codex\typein-v1-mvp, branch codex/v1-mvp.
Canonical current source SHA, acceptance matrix and immutable evidence paths are in
C:\Github_folder\take-india\docs\MVP_PROGRESS.md and LIVE_AUDIT_STATE.md.
This is the execution handoff; dated failed evidence remains in the audit and full-local-recovery.md.

## Local verification and release boundary

The original baseline is 38 real local API/PostgreSQL/browser checks. The added acceptance is
14 separate checks (the original12 retained plus2 waitlist-wiring cases) for owner service/settings/staff/class/demo/public booking, every dashboard tab,
deep/back/forward/reload/mobile keyboard, cold auth/warm navigation/failure states, delayed GET versus
mutation/logout/merchant changes, and two merchants sharing one customer phone/WhatsApp sender.
The final reviewed source must have BOTH reports passing at its exact SHA/schema, zero skips/retries/global errors.
The owner-run staging helper now requires both reports. Earlier baseline38/38 at9bc5c26 is historical
until final-state regression is recorded. Never claim a prepared/running/mocked check passed.

The standing human local-automation instruction authorizes agents to create fresh guarded disposable
loopback PostgreSQL targets, initialize only the sealed reviewed test schema, use synthetic data and
run evidence-based fix/test cycles. No per-SHA/container owner command relay is needed. Keep the
frozen canonical LOCAL_AUTOMATION_AUTHORIZATION.md bytes unchanged. Failed report archives and available historical targets remain preserved; original4a532 was unavailable when Docker resumed, as recorded in the canonical audit; do not reuse/reset/truncate them. The per-run standing manifest records exact code,
schema, policy and full container identity; the original one-run approvals are not rewritten.

The verified no-push/no-deploy restriction remains. No shared/staging/production/waitlist database
tests or migrations, main merge, DNS/provider changes, real messages/email or financial actions
are authorized by local acceptance. Shared migration and deployment remain explicit owner actions.

## Reviewed schema and deployment order

Preserved P1 candidate: v1-integration@2b8f842f5d414511ad9e43815b1190769d5f7d50 in
C:\Github folder\take-india-v1-integration. Accepted P1 SQL SHA-256:
C3D4F3BBAA036032923D3DDF0EE725D247DA624FC53B67D490EF68472B7CD9B4.
Its owner upgrade/downgrade/re-upgrade/cleanup rehearsal already passed; do not repeat unchanged rehearsal.
The full feature schema was owner-rehearsed down to c82a6d91e5f0 and back to sole head9e72b1a430c6.

| Review file in docs/migrations | Use | SHA-256 |
| --- | --- | --- |
| mvp_disposable_full_schema.sql | Fresh verified disposable local database only | 9CDFED0173DA15190885C91AD8F3453C6D4E00C00A49AA78F7E80D1857481223 |
| mvp_feature_downgrade.sql | Historical disposable rehearsal only; do not downgrade live feature data | 6407A14EE958D1FB531115D46A87B3DBC4E569DC2241B161DB2E6D002D1A3FF0 |
| mvp_from_integrated_whatsapp.sql | Exactly c82a6d91e5f0 to9e72b1a430c6, separately owner-reviewed before shared use | E880907615A2E1595A1DFC923B9E6B871FA41633EE75E2BC4F68DD46436E7C95 |

One chain: a81d7e4c902b -> c82a6d91e5f0 -> f02a8b6d4c11 -> 03c7d9e21a60 ->
7a41f0d62b33 -> d6f8a2c071bb -> 8c4a0e71d925 -> 9e72b1a430c6.
The existing Meta webhook table/route and integrated WhatsApp inbox remain separate.
No schema change was added during E2E recovery/navigation work.

Dependency order after final local acceptance: resolve automatic deployment triggers; separately
approve exact branch pushes; owner verifies private Railway-to-Neon staging mapping/current schema;
owner reviews/applies accepted P1 then feature SQL as appropriate to the actual current revision;
owner deliberately deploys the reviewed feature commit to staging and verifies source/schema/health;
finish private configuration and controlled provider Test Mode/delivery/physical-phone checks;
separately approve production setup/application/deployment and live evidence; then five-business pilot
and explicit public-signup launch approval. A branch push may deploy and must not bypass this order.

## Local coverage and responsiveness limits

Baseline includes browser signup/onboarding/finish-to-public-link for all six agreed business labels;
other setup/assertions are API-assisted. Added owner cases perform browser service create/pricing edit,
staff assignment, class teacher/time/capacity/demo controls, profile/UPI settings and public booking/manage.
This is desktop Chrome plus Pixel7-emulated Chrome, not physical devices, Safari or actual providers.
Same synthetic API750ms-delay measurement: before warm Bookings1051ms desktop/1054ms mobile with
loading text; after218ms/197ms with cached content visible and no loading text; merchant/me reads3 to0.
Both booking GETs still run, including background revalidation. Real-API timings are in added sanitized
reports. These local measurements are not a production latency guarantee.

Cache is memory-only, maximum32 tenant/query entries with60s reuse; mount/focus revalidates, mutations
invalidate, auth/tenant/logout boundaries purge, stale responses cannot update a later generation/owner.
Cold auth/data has neutral placeholders; errors remain visible. No credentials/customer cache in storage.

One shared Typein WhatsApp identity is retained. Only approved parameter values carry merchant/service/
local time/owned-link personalization; no arbitrary template editor or separate merchant sender exists.
Consent continues to name the business and typein. No inbound chatbot or customer-initiated fallback was
added. Incoming opt-out/support requests require the existing owner/support process; do not claim an
automated global opt-out workflow or unlimited messaging quota. Verify current Meta account/quality/
capacity privately and pause consent-based sends when the owner/customer withdraws permission.

## Push gates and staging application/deployment

The P1 push remains separately approval-gated and **NOT EXECUTED**:

```bat
git -C "C:\Github folder\take-india-v1-integration" push origin 2b8f842f5d414511ad9e43815b1190769d5f7d50:refs/heads/v1-integration
```

First resolve these unavailable trigger settings in the owner consoles, without pasting secrets:

1. GitHub repository Settings: external push webhooks, installed GitHub Apps and deployment integrations; whether either
   candidate branch would cause an automatic action. Repository workflow/hooks inspection did not establish external rules.
2. Railway project `take-india`: PR/ephemeral/custom environment rules and automatic source deployment effects. Historically verified metadata
   showed staging `typein-v1-api` tracks `codex/railway-migration`, one replica, no staged changes; that alone does not establish PR rules.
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
candidate. Then, after the **new** SQL review/rehearsal and all38 baseline and14 added full-local checks pass for the exact feature commit, the following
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

## Separate early-access and booking configuration

The storefront requires NEXT_PUBLIC_WAITLIST_API_URL at BUILD time while the existing public signup
flag remains false. NEXT_PUBLIC_API_URL continues to address V1 booking APIs; there is no fallback
from the waitlist setting to V1. Use a distinct credential-free HTTPS base, either the origin or its
/api/v1 base (optional trailing slash). Query strings, fragments, credentials, unrelated paths,
the same booking origin and known V1 hosts are rejected. Local HTTP is allowed only for loopback tests.
Configure the public setting BEFORE each appropriate Vercel build/rebuild; changing runtime values
does not update an already-built NEXT_PUBLIC browser bundle. No provider variable value was retrieved.

Read-only advertised destination metadata18Dec: production waitlist service2be22667-c09d-40a6-90f1-46cea7fa8d8e,
project4c4826a8-0f8d-4ca3-8414-9f0cec36fed7/environmenta6c41c6a-c254-430f-8a66-e1397afe3c6d,
public origin https://typein-waitlist-api-production.up.railway.app (base path /api/v1).
This is advertised domain/source metadata, not live CORS/submission/database/acknowledgement proof.
Owner or separately authorized release checks must confirm the intended origin and allowed storefront
hosts. No real signup is sent by automated local tests; they intercept a separate loopback fake origin.
The visible baker option is removed; remaining payload enum values and consent/error/accepted behavior
are unchanged for compatibility with the existing separate waitlist service. Do not move its route,
schema or data into V1. Existing booking and12 added cases are retained; new transport coverage adds2.

## Owner diagnostic and production-plan prerequisites

Before the owner uses the existing gated staging command, set the local interpreter in Windows CMD:

```bat
set "TYPEIN_E2E_PYTHON=C:\Github_folder\take-india\backend\.venv\Scripts\python.exe"
```

The current approved full source SHA comes from the canonical release queue and matching38+14
reports; OWNER_REVIEWED_FEATURE_SHA in the command is an explicit substitution prerequisite, not
an executable approved value. The helper runs LOCALLY via Railway environment injection with
--no-local, uses the checkout/Git/local evidence, and refuses wrong staging identity/revision.
It is NOT a production migration command. No production helper or automatic migration was added.

For production, first establish exact NEW V1 service/database identity and every existing schema
revision/object. The existing base-to-head render can be separately reviewed only if a NEW target
is verified empty; its disposable-local approval is NOT production SQL approval. Do not duplicate
that artifact or assume an executable production apply plan is ready while target/schema are unknown.
Use target-specific owner review/application, then approved source deployment; no stamp/repair or
automatic downgrade. Preserve effective app.v1_main:app entry point, one worker/replica, private log
flags, reviewed APP_REVISION and /ready schema check. Provider configuration/deployment stays gated.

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
  `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_WAITLIST_API_URL`; dashboard public `VITE_API_URL`. Backend credentials must never enter frontend variables/bundles.

The production names-only, non-connecting diagnostic is `python -m scripts.check_v1_runtime`, run from
the accepted LOCAL backend checkout with environment-only private injection for the verified production
V1 service. The Docker image does not copy scripts; do not use container SSH for these modules.
Do not use the production waitlist service. The read-only plan diagnostic is
`python -m scripts.check_razorpay`; source uses environment only and emits mode/match/pass-fail, not provider bodies.
No callable Razorpay connector was available in the fresh check. Neither private diagnostic was run by the agent. Do not run deployment/verify.py: it is a historical Phase1/seeded-data check, not the9e readiness check. Use the reviewed deployment commit plus /health and schema-aware /ready evidence.

Read-only provider metadata recorded in the canonical audit on18 December (templates) and17 December (Resend): the six required templates are Approved/Utility/en on the selected typein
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

Last audited Railway inventory had staging V1 and production waitlist; verify the current inventory before release. No production V1 service was found in this project.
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


## 27 December 2026, Asia/Calcutta — Stage 1

Use the Stage 1 founder setup guide before any shared migration or release. The old API expects revision 10ac00000006. Pair a compatible API with the migration and keep backups and the Stage 1 alert job separate from application services.

See [Stage 1 founder setup](stage-1-founder-setup.md).
