# typein live audit • local pilot candidate

20 December 2026, Asia/Calcutta · P12/P13 · pilot branch `codex/v1-pilot-fixes` · local evidence only. The original handoff and historical audit remain in the coordinating take-india docs worktree. See [scope and next gates](MVP_PROGRESS.md).

## Scope and schema

- Baseline 6f768d4. Local Phase 1 checkpoint 1363660 used 305 offline + 42 SQLite checks and a targeted browser pass. Phase 2 checkpoint 231c67f used 324 + 42, UI checks and both corrected calendar cases. The later full runs below supersede those partial browser runs. Clean local QA commits bound the Docker permission to the source before each checkpoint. These are not publication branches.
- `backend/alembic/versions/10ac00000001_pilot_critical.py` extends booking status, defers new trial start, adds payment, cancellation, retention and balance fields, and backfills service title, category and duration per merchant. Falls back to elapsed appointment time where necessary. Keeps the existing total as historical price.
- `backend/alembic/versions/10ac00000002_pilot_operations.py` adds business details, owner resource reference, contact and map options, booking note, staff preference and attendance timestamp. Backfills customer display name via merchant and customer IDs. Adds one redirect reservation per hashed sender. Existing assignments remain pinned when preference is unknown.
- Backfills reflect the values available at migration. They cannot reconstruct names or service details overwritten before that point. Both reverse migrations refuse to discard incompatible pilot state. Upgrade and downgrade SQL files plus the local full schema are under `docs/migrations/pilot_*`. Preserve the historical SQL and independent cookie refresh duration.
- QA source e2e3ea9 verified both heads on fresh PostgreSQL 18 with legacy records. Application-level cases also used 50bcfac and 4a81394 before the final test-only edits. The final local checks are recorded below.

## Local regression evidence

The verification worktree is `typein-v1-pilot-fixes`. The local QA branches are synthetic test provenance only. Compare source trees with Git if rechecking. The two frontends ran against loopback HTTP servers. Payment, mail, Turnstile and WhatsApp providers were simulated.

| Final lane | Verified result |
| --- | --- |
| Backend database-free | 328 passed |
| Waitlist isolated SQLite | 42 passed |
| Integration on fresh local PostgreSQL 18 | 43 passed |
| Node tests across e2e, release and landing | 44 passed |
| Real API and PostgreSQL browser journeys | 48 passed across desktop and mobile Chrome emulation |
| Owner acceptance, navigation and shared sender | 14 passed across desktop and mobile Chrome emulation |
| Mocked browser | 34 passed |
| Ruff, both frontend lint and type checks, Vite and Next production builds | Passed |
| Migration rehearsal | Full schema, two downgrades and two upgrades with synthetic legacy records verified at both heads |

The QA runner used these Windows CMD invocations from the pilot worktree. `work\check.cjs` is the local, untracked environment isolator. Use the committed entry points below for another machine with the prepared toolchain. The early runs caught old calendar and trial assumptions, old fixtures for authenticated requests and pre-onboarding merchants, and label assertions. A Windows pytest temporary-directory collision was resolved with a new isolated directory. A final assertion expecting an empty database after the populated migration rehearsal was corrected to verify the seeded merchant and revision. These were explicit reruns. No failing test was excluded.

```bat
node work\check.cjs lint unit
node work\check.cjs types prepare
node work\check.cjs fresh-backend
node work\check.cjs fresh-full
node work\check.cjs fresh-acceptance
node work\check.cjs mocked
node work\check.cjs rehearse
node --test e2e/*.test.cjs scripts/*.test.cjs e2e/*.test.mjs landing/scripts/*.test.mjs
```

The Node command ran via a sanitized `node -e` wrapper with a count-only reporter. The other runner commands wrap the following tools. Use a trusted isolated shell with the prepared application dependencies, no inherited provider or database configuration, and no environment files loaded.

```bat
cd backend
python -m ruff check app unit_tests alembic --output-format concise
python -m pytest unit_tests/test_waitlist.py -q --tb=line -p no:cacheprovider
python -m pytest unit_tests --ignore=unit_tests/test_waitlist.py -p unit_tests.no_io_guard -q --tb=line --disable-warnings -p no:cacheprovider
cd ..\storefront
node node_modules/next/dist/bin/next typegen
node node_modules/typescript/bin/tsc --noEmit
cd ..\dashboard
node node_modules/typescript/bin/tsc -b
cd ..
node e2e\prepare.cjs
node e2e\verified-local.cjs backend
node e2e\verified-local.cjs full
node e2e\verified-local.cjs acceptance
node e2e\run.cjs mocked
node e2e\pilot-rehearsal.cjs
```

The fresh lanes require the approved local Python interpreter via `TYPEIN_E2E_PYTHON`, a clean commit, the existing local dependencies and the approved Docker engine. The rehearsal executes the committed Alembic-generated SQL with stop-on-error. It is distinct from applying an online migration to a shared environment.

## Release and pilot checks

- Phase 4 (9d35d8e) added two dry-run tests. Full unit result became **330 + 42**. The **123** release checks overlap other suites. `python scripts\verify_release_gates.py` ran using the project interpreter. Names missing locally were reported separately. One head and three generated SQL comparisons passed. Verified the Vercel request builder in memory for preview and production, without deployment. Razorpay support ticket 22448753 requires a Test Mode success and later an authorized live capture.
- Phase 5 verified both API onboarding paths, Sunday opening, late salon hours, staff, UPI, 14-day trials and public storefront reads. A clean wrapper called `node e2e\verified-local.cjs seed` with the existing Python interpreter and no inherited database settings. The general test wrapper had been refused for setting an environment-file marker. The direct guard refused missing authorization and simulated production settings, and the launcher refused production (3 checks). Synthetic QA run `bd1d959b08eb7e5570f4afa1403587d6` on da9f98f finished with two merchants, zero billing payments and zero messages. No real credentials issued to operators.
- Staging, production, monitoring, restores, provider delivery, physical-phone outcomes and five owner sign-offs are unverified for this release. Existing live configuration has not been inspected or changed by this local run.


## 26 December 2026, Asia/Calcutta — Stage 1 local comparison

The codex/stage-1 worktree implements Packages 1–5 on top of 613231d. Revision 10ac00000007 is the single local schema head. A booking has a tenant-scoped dashboard page, owner contacts can be verified, and booking alerts use a durable queue with template set v1. Customer notices are drafts for the owner to open in WhatsApp. The only app calls to the WhatsApp transport are verified-owner alerts and replies to inbound messages accepted by the signed webhook. Stage 1 was tested locally. Production observations above are historical. See docs/MVP_PROGRESS.md for test evidence and pending packages.


## 27 December 2026, Asia/Calcutta — Stage 1

Stage 1 adds merchant payment and time rules, private photo storage, questions, separate messaging permission, address aliases and operator deletion. These are source changes in the local Stage 1 branch. This entry does not change the existing production snapshot.

See [Stage 1 founder setup](stage-1-founder-setup.md).

### Stage 1 local verification boundary

The app's owner reminder schedule, photo proxy, cancellation rules and device-facing booking changes are in codex/stage-1. The approved earlier release snapshot remains historical. The local release candidate uses the v1 owner alert set. The only automatic WhatsApp customer reply is tied to an eligible signed inbound message. An owner can review a customer draft and open it in their own WhatsApp. Revision 10ac00000007 was rehearsed on fresh disposable targets. See [Stage 1 progress](MVP_PROGRESS.md) for the exact local checks and [owner setup](stage-1-founder-setup.md) for provider and rollout steps.

## 27 December 2026, Asia/Calcutta — Stage 1 staging preflight

- Verified staging Railway API's public `/health` and `/ready` both returned 200 on `685c662b6c102c53ff67b578f212265ff1659bd9`; `/ready` reports `10ac00000006`. Independently verified the intended non-primary Neon branch `br-old-recipe-ax2f0gli` (`typein-v1-staging`) and `neondb` with exactly one Alembic revision `10ac00000006`, 9 merchants and 9 bookings. These checks supersede the earlier staging count snapshot for this run only.
- The names-only Railway read identified `typein-v1-api` in the correct staging environment and showed `DATABASE_URL` defined, but did not establish its effective database endpoint. The exact branch binding is unverified. Part 2 Step 3 stopped the release before the final draft and protected baseline checks. No secret values were read and no shared systems were changed.
- Stage 1 release candidate `579f73422d73173e3ed2d75c38ac06eb42e9674f` passed the required tests on a clean local worktree only. Details and safe preflight observations are in [release evidence](../work/stage-1-staging-evidence/579f734/summary.json). The only next owner action is a private same-endpoint confirmation.

## 27 December 2026, Asia/Calcutta — Stage 1 live staging correction

- Supersedes the earlier unverified staging database binding and schema 06 snapshot. The founder confirmed the live endpoint match. Verified snapshot `snap-orange-dust-axbv96aa` and applied the single reviewed staging transaction. Neon staging has exactly one Alembic row `10ac00000007`, with 9 merchants and 9 bookings before and after, five added tables and no missing payment or refund rule backfills.
- Staging API release `579f73422d73173e3ed2d75c38ac06eb42e9674f` is healthy and ready. Staging dashboard `dpl_7g9KYZyws6HtmzV2CfASz46vRZga` and storefront `dpl_J6RxGs36Uo1KvXuJqEJDcS6jQQLU` are READY exact Preview deployments. Both existing staging aliases were verified on them. The branch Preview reuses the existing shared waitlist URL with explicit owner approval. No waitlist submission was made.
- Staging owner alert job `7e2b156e-1c8b-49a4-8a0e-6afa16c8a9d9` runs every ten minutes. The first automatic run completed with zero deliveries and errors. It does not establish real email delivery. The current Studio Saanjh QA public service is visible but the billing lock stops booking. No booking flow or storage round trip has passed in staging. See the [staging execution evidence](../work/stage-1-staging-evidence/579f734/staging-resume.json) and [progress tracker](MVP_PROGRESS.md).

## 27 December 2026, Asia/Calcutta — Staging Sentry and QA account

- Staging API now has SENTRY_DSN by Railway reference to the staging reminder job. No value was read. Deployment 20652981-db23-4aa9-a292-8150457922f5 succeeded on 579f73422d73173e3ed2d75c38ac06eb42e9674f with both health checks at 200 and schema 10ac00000007. This supersedes the earlier Sentry setting absent observation, and establishes configuration only.
- The four 06:45:14.179 UTC error-severity rows on the earlier staging API deployment matched the four Uvicorn startup INFO messages using server-side filters. Neither a traceback nor failed startup matched. Stage One Test Studio is the approved replacement test tenant; its two live service entries and two FAQs were verified. No test bookings or media changes were made before the user stopped Computer Use. [QA evidence](../work/stage-1-staging-evidence/579f734/staging-part7-qa.json).

## 27 December 2026, Asia/Calcutta — Stage 1 live booking observations

The staging release served an online pay-at-visit booking and two advance claims for Stage One Test Studio. Acceptance of the noon claim was verified. The 4 pm claim remained in review with its slot blocked after the browser stopped. One fallback email acceptance was recorded for each tested event; three Resend successes were corroborated without exporting payloads. The API log rows classified as errors in the test window were INFO-level provider success and email acceptance messages. No production systems or Studio Saanjh bookings were changed. See [booking smoke evidence](../work/stage-1-staging-evidence/579f734/staging-part7-bookings.json).

## 27 December 2026, Asia/Calcutta — Stage 1 staging cleanup verification

The standalone staging QA tenant now has four tested bookings confirmed cancelled by read-only row checks. The 4 pm Colour rejection released the slot. The customer Haircut move generated one accepted owner move alert. The paid-test Colour cancellation was closed with simulated refunded resolution. No WhatsApp draft was sent and no money was moved. The protected exact booking deep-link and final responsive checks are pending. See [follow-through evidence](../work/stage-1-staging-evidence/579f734/staging-part7-followthrough.json).


## 27 December 2026, Asia/Calcutta — Staging signed-out return and 390 px review

Verified exact protected booking return after founder sign-in. At 390 px, the staging store, booking form, agenda and booking card showed no horizontal overflow or clipped/overlapping controls. Pending-payment layout was not rerun against staging after cleanup. Sentry issue access requires the typein organization sign-in. All four scoped test bookings are cancelled and no refund remains due. [Final read-only review evidence](../work/stage-1-staging-evidence/579f734/staging-part7-final-review.json).

## 27 December 2026, Asia/Calcutta — Stage One Test Studio alert contact

The authorized staging-only update verified that alert_phone_verified matches the effective current alert phone for exactly one merchant. This supersedes the prior unverified-contact observation for Stage One Test Studio alone. Settings and live alert delivery remain unobserved. [Evidence](../work/stage-1-staging-evidence/579f734/staging-whatsapp-owner-verification.json).

## 27 December 2026, Asia/Calcutta — Stage One staging owner alert accepted

The owner’s phone booking produced one v1 WhatsApp owner alert accepted on its first attempt. No error code or fallback email was recorded. This supersedes the prior unobserved-alert state for this staging booking. [Evidence](../work/stage-1-staging-evidence/579f734/staging-whatsapp-owner-verification.json).

## 27 December 2026, Asia/Calcutta — Stage 1 go-live staging and production boundary

- `codex/stage-1` release `0bd7767ca6749ef635c0771e20b1dbd07c7df4e5` is live in staging. Railway API `687fe626-b932-4209-b1fa-6559858fa305`, hourly owner-alert job `94683545-de37-4321-8fa0-eb16614bf348`, and reminder job `292e059c-70ab-4a4b-b4e0-c426c63c8ac0` succeeded. API `/health` and `/ready` returned 200 with schema `10ac00000007`. The two approved staging aliases map to dashboard `dpl_4vN4No1bAYzrLmxMXccbHZUaFTCj` and storefront `dpl_GvAQRxJgtzEQKwWsFXHFvp8wARdk`, both Ready Previews at the exact SHA. Owner-alert schedule is `10 * * * *` UTC. No WhatsApp message was sent manually.
- Production read-only baseline: API rollback deployment `f85b2f5a-f6dc-4664-8c10-d4253694ddaf`, dashboard `dpl_6grvLCQ2hn2hX4eFKxwhwSecpUFv`, storefront `dpl_Djqaky8Se77dLiYVBHicMEj2vyc5`, all on `613231d`. Production endpoints respond with schema `10ac00000006`. Exact Neon branch `br-noisy-rice-ax5wgylc` has that sole revision, zero merchants and zero bookings. The production API metadata has a database-setting name only. This run did not establish that its active connection targets the named branch.
- Production patch `26383a12-661e-478b-94ac-3c078d89718f` contains only the named two photo storage credentials and was not touched. B1.3 stopped the release before backup or production writes. The reviewed SQL file hash matched locally. [Evidence](../work/stage-1-go-live-evidence/0bd7767/go-live.json), SHA-256 e74191f8fdf23b881e792023ebff3538a97a430726ac866c08c5b053a54d9924.

## 27 December 2026, Asia/Calcutta — Stage 1 production supersedes the B1.3 hold

- Direct founder confirmation resolved the masked hostname comparison. Fresh rollback snapshot `snap-summer-pine-axfhufey` exists on `br-noisy-rice-ax5wgylc`. Reviewed SQL checksum `2ed1f83493667e6fcd7e8c85041d4c4d5d6f2b2f4f95954e301c147ff2989796` matched. Transaction committed revision `10ac00000007` and five new tables. The before/after read-only aggregates were 0 merchants and 0 bookings.
- Production API `37e1dc4b-8f15-40b7-a760-e7a48881ff1d`; Vercel dashboard `dpl_4pB7nvoBa5hARQzowcuGrm9wivQX`; storefront `dpl_GaWdy2kddPNvZS6gKk4BZmMPWstb`. All are running `0bd7767ca6749ef635c0771e20b1dbd07c7df4e5` at the approved production addresses. Health, readiness, CORS, unknown photo 404 and content checks passed. Photo storage settings were checked by name only.
- Owner alerts service `daa27425-503a-43e6-8c5f-2013ef93df8a` uses v1 and has no public address. Active deployment `b7d1071c-c956-48ca-934a-2d2d6325fb04` completed its first automatic run at 11:00:38 UTC, with all delivery counts zero. Trial reminders `012a7d5b-5df4-435f-8c7f-84663f23747e` succeeded with the previous production command and schedule. Four pending Meta review records, including one Marketing classification, keep both production selectors on v1. Verified changes and no-write boundaries are in [production evidence](../work/stage-1-go-live-evidence/0bd7767/production-live.json), SHA-256 264ea05a68b5ec1023e1f81ed46a7a4bcb2f1da155c740c2bd1a2016907f4667.

## 27 December 2026, Asia/Calcutta — Stage 2 local schema foundation

Guarded Docker Stage 1 metadata run d84b93329710ba41663424e7b08f8a97 verified ck_merchants_merchant_business_vertical, ck_schedule_exceptions_exception_kind and uq_booking_demo_customer. Stage 2 migration rehearsal 74f69389b6226b1c1c45a3e78e03d0da and Stage 1 compatibility rehearsal 2d3308424ad982a0307dfaffdaa70dc9 passed at 5be0072. No staging or production revision changed. See the [Stage 2 checklist](STAGE_2_CHECKLIST.md).

## 2026-12-27 IST | Stage 2 source checkpoint

The local Stage 2 branch remains separate from the Stage 1 release. Stage 2 source through E19 adds the owner PIN, morning and monthly owner alerts, money and client views, and a batched public opening-times route. The guarded migration target is `10ac00000008`. These are source facts. No Stage 2 production or staging rollout is inferred from them. See [MVP progress](MVP_PROGRESS.md) and [Stage 2 checklist](STAGE_2_CHECKLIST.md) for actual verification and open items.

## 2026-12-27 21:59 IST | Stage 2 local verification correction

At local commit `9df23a5`, Today identifies the specific claimed plan payment that an owner sees. The server scopes that ID to the plan and merchant, treats a repeated decision as idempotent, and refuses a stale contradictory decision. PostgreSQL verified the two claims were handled separately with no duplicate receipt. The same run verified that the last plan session was reserved once under concurrent requests. [Verification status](MVP_PROGRESS.md).

## 2026-12-28 10:12 IST | Stage 2 staging preflight and review corrections

The approved staging branch br-old-recipe-ax2f0gli still has a single 10ac00000007 revision with 10 businesses, 8 customer records and 18 bookings. All three staging Railway services are healthy on 0bd7767 and have no draft. The designated test store has a current trial. Production branch checks were read-only and found no Stage 2 production follower across the reviewed Railway and Vercel services. No migration or release was attempted. See the [read-only evidence](../work/stage-2-evidence/staging-readonly-20261228.json) and [tracker](MVP_PROGRESS.md).

A protected CSV downloads only after the session PIN unlocks. Dashboard errors from download requests are JSON supplied as a blob, so the early Stage 2 app did not surface the PIN prompt at Export. The fix parses bounded JSON error blobs and retries the original request once after unlock. The earlier audited completion records remain in place. The 1032342 mobile regression proved one download after unlock and checked the ordinary staff booking path without an unlock. Local guarded database checks also confirmed that recurring plan payments observed in the 9be6ccc full browser run each registered one receipt and advanced the associated monthly deadline or session total.

## 2026-12-28 10:51 IST | Stage 2 calendar review and template verification

Local Stage 2 calendar tests at 6519e17 verified that an empty class in the owner's calendar links to its roster and that selecting another date does not change the rules of the Today view. The staging migration check itself was also verified read-only against the separate Stage 2 rehearsal. It identified the deliberately old-style insert without flagging the backfilled names, consent or money entries.

Meta created and returned Utility, Pending records for owner_booking_changed_v3 and owner_day_summary_v1. The read-back matched the approved English text and both buttons. See [evidence](../work/stage-2-evidence/meta-stage-2-verification-20261228.json) and the [progress tracker](MVP_PROGRESS.md). No other template changed. No staging or production release was started.

## 2026-12-28 11:47 IST | Stage 2 release and verification checkpoint

Stage 2 e2ed6a1f54a5d7d6e164d5d81222c4dd72d94327 is serving staging. The confirmed Neon recovery copy preceded the single 07-to-08 transaction. Public readiness 200 returned schema 10ac00000008 and the exact deployed revision, the two approved staging origins returned their own CORS headers, and an unlisted origin was denied. Both Vercel Preview aliases and compiled API settings matched the exact commit. Four staging severity errors were classified as Uvicorn startup lines. The bounded deployment interval showed no HTTP 5xx, application exceptions or selected private-data markers. This log check preceded the studio journeys and does not prove their runtime. See the [tracker](MVP_PROGRESS.md). No production mutation.

## 2026-12-28 IST | Stage 2 staging continuation and Docker recheck

On the codex/stage-2 worktree, staging owner-alert configuration and no-send dry run passed. The scoped automatic delivery run at 06:25 UTC recorded all counters zero. The original hourly schedule was restored and deployment 77d2593c succeeded at e2ed6a1 with no staged changes. Neither WhatsApp selector changed.

The Stage One Test Studio owner session was verified. Returning Quick add, the two-hour closure and a nine-visit repeat series with one excluded conflict were exercised. A scoped staging aggregate confirmed all nine repeat visits and both temporary appointment tests were cancelled and two future fixtures remained confirmed. The class and two offers were created. Twenty synthetic students imported, and the class reached 22 seats with a one-time and free-trial booking. Monthly renewal advanced the paid date to 27 January. The three-seat workshop and ten-session plan succeeded through simulated payment review, and an included visit booked. A walk-in, cash, four-week follow-up and a no-show passed. The appointment payment attempt reached the configured public phone limit. Staging attendance, remaining checks and final privacy scan are separate. The owner reports setting and locking the test PIN privately. The repeat and client tests did not use any external payment or manually send messages.

The import test showed a data-rule discrepancy: the owner import accepted 20 people on one approved test contact although public booking enforces a maximum of ten active people for a contact. Evidence and resolution remain open. The owner requested a docs-only commit followed by guarded Docker backend and Stage 2 schema checks, without pushing. See the [checklist](STAGE_2_CHECKLIST.md).

## 2026-12-28 16:05 IST | Stage 2 signed-in staging and local Docker confirmation

The staged app remains e2ed6a1 on schema 10ac00000008. The existing automatic alerts schedule ran once at 06:25 UTC during the reviewed test with all delivery counters zero, then returned to the original hourly minute 10. Restoration deployment 77d2593c succeeded. Staging checkout with a browser-issued Turnstile token succeeded for test class and plan flows. Guarded local PostgreSQL and migration rehearsal passed after the docs-only 09becbf checkpoint.

The authenticated studio browser verified workshop attendance, monthly renewal, session consumption and adjustment, and the locked-session permissions. The portal enforced the per-number public booking limit during the separate salon advance check. Import accepted more active people per contact than the public path allows. The scoped cleanup and log counts, including the API severity-label mismatch, are recorded without contact data in the [staging evidence](../work/stage-2-evidence/stage-2-staging-execution-20261228.json). See [MVP progress](MVP_PROGRESS.md) for remaining gates. No production action.

## 2026-12-28 21:09 IST | Stage 2 RC2 staging release

The exact RC2 branch advanced after the fresh follower check. Railway deployed only the staging API, owner-alert job and reminder job. Public staging health and readiness plus approved-origin CORS verified, and the two READY RC2 Vercel Previews now serve the existing staging aliases. Schema remains 10ac00000008. The dashboard API host is in a lazy-loaded public chunk. The storefront retains the explicitly approved waitlist URL. Normal alert configuration remains v1 and day WhatsApp disabled. Deploying did not constitute a staging acceptance test or production update. See the [RC2 evidence](../work/stage-2-evidence/stage-2-closeout-20261228.json) and [progress tracker](MVP_PROGRESS.md).

## 2026-12-28 21:38 IST | Stage 2 RC2 staging journeys complete

The same five RC2 staging deployments remain active at schema 10ac00000008. On the founder-authorized studio, the salon advance passed with cap restored to 5, and all five regression journeys passed on the deployed code. One Meta messages POST returned HTTP 200 at 15:56:42.513 UTC in the included-booking interval. This documents provider acceptance from scoped logs, without exposing a provider reference or asserting device receipt. Staging cleanup retained the original confirmed visits, offers and class. See the [sanitized evidence](../work/stage-2-evidence/stage-2-closeout-20261228.json) and [progress tracker](MVP_PROGRESS.md) for the exact remaining non-staging gates.

## 2026-12-29 00:44 IST | Stage 2 production verification complete

The founder-approved RC2 production release supersedes Stage 1 on the API, both jobs and both Vercel live aliases. Neon branch br-noisy-rice-ax5wgylc now has sole revision 10ac00000008. No secret value was read. Current active Railway/API and jobs deployments are fcff0b4e, a590de7f and ed6c680c. Current Vercel dashboard and store are dpl_66jdCh6KhZ8eiq55pbT6F4YPT9tQ and dpl_BFSa1LMhjfmX1kikLopg46Xkugnm. The C3 dry-run and first automatic run evidence, scoped log classification, D3 checks, public read-only check and protected settings are recorded in the [release evidence](../work/stage-2-evidence/stage-2-production-rc2.json). The production phone walkthrough and real receipt remain separate. See [progress](MVP_PROGRESS.md).
