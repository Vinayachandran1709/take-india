# typein MVP progress • pilot candidate

20 December 2026, Asia/Calcutta · P12/P13 · `codex/v1-pilot-fixes` · worktree `typein-v1-pilot-fixes` · parent `6f768d4`.

This is the portable branch record. The coordinating `take-india/docs` worktree retains the owner-approved PROJECT_HANDOFF, LIVE_AUDIT_STATE, MVP_PROGRESS and LOCAL_AUTOMATION_AUTHORIZATION. Continue from the latest dated entry there. Private provider evidence stays outside Git.

| Phase | Local result | Next external gate |
| --- | --- | --- |
| 1 • 1363660 | Critical payments, history, setup and links verified locally | Review migration and live UPI handling |
| 2 • 231c67f | Owner operations, customer experience and messaging verified locally | Check real delivery and device layout |
| 3 • 5d91f5a | Complete local regression suites green after fixes | No claim about physical devices |
| 4 • 9d35d8e | Offline verifier and owner sheet ready | [4B release and device evidence](PHASE4_LIVE_VERIFICATION.md) |
| 5 • this checkpoint | Synthetic yoga and salon verified. Runbook and tracker prepared | [5B five actual businesses](PILOT_ONBOARDING_RUNBOOK.md) |

## Acceptance matrix

Verified means local code review and applicable automated tests only. See [test evidence](LIVE_AUDIT_STATE.md).

| Decision | Local verification | Main evidence |
| --- | --- | --- |
| 1 | WhatsApp store positioning. Copy-only home edits. Existing design, video and marketing tag preserved | Source diff and browser/build suites |
| 2 | 14 days from completion, original expiry retained | Solo signup and populated rehearsal |
| 3 | INR only, monthly ₹1,999. No in-repo PDF generator found for a glyph change | Currency review and subscription tests |
| 4 | Claim holds capacity, confirmation only on receipt, offline balance | Full UPI and acceptance journeys |
| 5 | 15/30-minute holds, one claim per phone and business until resolution, release on rejection | Full API and UI flows |
| 6 | Disclosed customer cancellations only. No business/late retention | Retention unit cases and full API flows |
| 7 | Seven-day default 10 am–8 pm, editable hours, early Sunday and late evening, legacy preservation | Onboarding, PG rehearsal and sandbox |
| 8 | Preserve adequate capacity/teacher changes. Time or insufficient capacity requires explicit cancellation | Exception tests and full class journey |
| 9 | Owner opt-in within existing onboarding, resource overlap prevention | Solo journey and two verified sandbox setups |
| 10 | Confirmation within 24 hours of first mark. No demo reset or capacity override | Attendance boundaries, correction and demo race |
| 11 | Slug editable before first booking only. Existing link and QR warning | API lock and Settings |
| 12 | Inbound-only redirect capped by phone and service window, no echo/status loops | Real local concurrency, mocked delivery, dry-run |

| Additional requirement | Local evidence |
| --- | --- |
| 1 • Review operations | Owner alert, Needs verification, capacity and rejection tests |
| 2 • Immutable service details | Backfill and edit/reschedule tests. Stored total retained |
| 3 • Names and one seat | Two names on one phone retain booking display names. Note and group help in UI |
| 4 • UPI safety | Rejections for onboarding, new service, editing, reactivation and settings in both emulated viewports |
| 5 • Recovery links | Additional hashed aliases, explicit owner response, original link works, no raw link in listing, scrubber and access-log checks |
| 6 • Messaging | Six template tests, optional unchecked consent, duplicate/status/echo and rolling day rules |

**Release status** • No pilot branch push, shared migration, provider change, live send, charge or deployment performed. Controlled verification and incident handling are in the two linked sheets. No real pilot has been counted. Final public admission requires owner sign-off.

## 26 December 2026, Asia/Calcutta — Stage 1 Package 2

- Added the tenant-scoped, no-store booking detail endpoint and dashboard page. Agenda links use the booking ID. The shared booking card asks who cancelled and retains the first cancellation timestamp.
- Focused Python suite 58 passed, Ruff passed. Mocked detail and login journey passed on desktop and mobile. Dashboard types and lint passed after moving the action hook out of the component module.
- Screenshots from the synthetic mobile run are in work/stage-1-screens. No deploy or shared schema change. Next package is 3.

## 26 December 2026, Asia/Calcutta — Stage 1 Package 3

- Owner email and WhatsApp checks, dashboard controls and verification page added. Inbound verification uses the existing signed webhook and stores digests instead of raw codes.
- Ruff passed. Focused Python suite 51 passed. Contact settings and email confirmation browser checks passed on desktop and mobile. Synthetic mobile captures are in work/stage-1-screens.
- No provider operation or shared migration performed. Next package is 4.

## 26 December 2026, Asia/Calcutta — Stage 1 Package 4

- Stage 1 worktree commit d492ac9 adds transactional owner alerts and a bounded delivery worker. The template set remains v1. Alert links target the booking on the configured dashboard.
- Ruff and the 412-test guarded unit suite passed. The guarded fresh PostgreSQL suite passed all 50 checks, including rollback, double-claim protection and idempotent owner email fallback. Run e8ae013399b1dc9dd40a2cdab8159249. No real provider call or shared migration.

## 26 December 2026, Asia/Calcutta — Stage 1 Package 5

- Replaced automated customer booking WhatsApp sends with tenant-scoped owner drafts. Protected private links were checked against the seven-day expiry requested by Package 5. Only the signed inbound reply and verified owner alert worker can reach the WhatsApp transport.
- Reproduced the inherited verification timeout by holding the booking page's JavaScript. The rendered date field accepted input before the change handler existed, and the time slot never appeared. The booking date now enables after hydration. The original verification assertions are retained.
- Both frontend type, lint and production build checks passed in the isolated worktree. Browser artifacts and guarded database checks are recorded below when complete. No push, deployment, shared migration, real email or WhatsApp send.

- PostgreSQL passed 51 of 51 on disposable target 05b7474f4bc5e1b3b0e0adfa9100e303. The first run found that the new test used the same slug and email for both synthetic owners. The test now uses distinct merchants and checks cross-account reads and writes, one pending draft, token hashing and repeated status updates.
- A later mocked run timed out on the class timetable in desktop Chrome. Holding its JavaScript reproduced the same early-input loss on desktop and mobile. Both date inputs now share the hydration check. The existing timetable and verification assertions remain.
- The guarded Python suite passed 409, Node passed 51, and the offline release checks passed 113. See the Stage 1 browser and screenshot artifacts under work. Packages 6–15 remain outside this run.
- All 48 mocked browser cases passed on desktop and mobile, including the original expired-verification journey and both delayed-script checks. The stand-alone waitlist suite passed all 42 with its synthetic loopback origin configured.
- The first full browser and acceptance runs stopped before creating containers because the local Docker engine was offline. No browser case or database operation started in those runs.
- After Docker recovered, I stopped the first full browser run when the old onboarding phone label repeatedly blocked signup. The full and acceptance test locators now use the current phone and manual-booking consent labels. The form readiness check covers all booking fields, including service selections and customer details.

## 27 December 2026, Asia/Calcutta — Stage 1 browser verification

- The current storefront passed route type generation, TypeScript, lint and production build. Mocked Chromium passed all 48 cases and all 13 captures are 390 pixels wide.
- After the engine recovered, the first completed guarded runs passed 60 of 62 full cases and 10 of 14 acceptance cases. The failing expectations used the raw management date or counted customer provider sends removed by Package 5. The tests now check the formatted moved date, the exact replacement draft and the retained owner-only provider alert. The all-owner messaging scenarios already passed in both viewports.
- Final guarded runs passed 62 of 62 full cases and 14 of 14 acceptance cases on test commit 9cdb2a402d7abae95140178e14d8bc2f3744de3a. The latest mocked report passed all 48. Every browser case passed on its first attempt in those final runs, with no global, browser or server errors recorded. All 13 mobile captures were checked at exactly 390 pixels.
- Package 5 is complete in the local worktree. The next package is 6. There was no push, deployment, shared migration or real provider operation.

## 27 December 2026, Asia/Calcutta — Stage 1 final run

- Saved the final prompt and initial checklist at 25f5a3e. Correction implementation at 7210031 passed 409 database-free tests and all 53 integration tests on guarded target 86656a728b17bba59562e9ca997e5ad6. The schema comparison passed at the existing Alembic head. Detailed browser verification is part of the final review.

- Package 6 at 22535c4796ef775083211f86886321c9bbee707c passed 411 guarded database-free tests, 55 PostgreSQL tests on fresh disposable target 71c0636b5bff571c8d0a072d43e57c11, and the dashboard and storefront build checks. The PostgreSQL suite verified the UPI toggle and tenant-only duplicate-reference flag.
- The first mocked run passed 50 of 52. The QR test supplied the price in a Chromium route handler, but the manage page loads the price on the Next.js server. It therefore kept reading the default price. The fixture now changes the price in the local fake API and asserts both the returned amount and QR action. All 52 mocked tests then passed. The 390 px capture is work/stage-1-screens/manage-payment.png. Package 7 is next.

- Package 7 at 5367973 adds service payment modes and cancellation terms saved with the booking. The guarded database-free suite passed 428. The backend reported 56 passing PostgreSQL cases on disposable target 807a5edc3aaace3f4b2235e638f5af6b at 1879bec. The only source difference to 5367973 is the storefront money formatter's argument type. Both frontend build checks passed after the formatter correction. The booking snapshot and the exact refund boundary passed locally.
- Package 8 at 658733c adds reminder timing, deduplication and the Agenda list. The guarded database-free checks passed 428 and PostgreSQL passed 59 on disposable target c08b5d3f20366043ac043d6ee93f71ab. The concurrent job test created one first reminder. The job also passed quiet hours and the resolved-payment test without calling a sender. The dashboard lint, type and build checks passed. The first mocked run passed 50 of 52. The new Agenda links made the original test's substring selector ambiguous. The revised selector still checks both links. The next mocked run must verify that correction.

- The revised Agenda test and the Package 9 date controls passed all 52 mocked browser cases. Package 9 at fc22cad also passed the 428 guarded database-free tests, both frontend builds and the guarded PostgreSQL suite on disposable target 184a4b6aa7f76be0129f2304ecee679c. PostgreSQL checked the 18 half-hour starts, each saved gap, the 12:00/12:30 boundary, and the owner and customer difference across midnight.
- The latest merchant-local date is included in public and private booking responses so the storefront fields use the same day as the API. The fixture uses the test clock as well. Earlier attempts exposed an outdated reschedule double and an error-order regression for past times. The correction preserves the existing past-time error and verifies the new explicit owner/customer argument.

- Package 10 installed the two pinned libraries in the Stage 1 worktree only, verified Python 3.13 support, and passed 434 guarded database-free cases and 54 mocked browser cases. Both frontend lint, type and production builds passed. The fake-storage PostgreSQL suite passed after the test owner was loaded in the request's session at 2750a60, disposable target c67ace66acdb57a7cc45e7841230b5d4. The first test had bound the owner to the fixture's separate session, so an unrelated profile save could not refresh it. The corrected test checks the actual persisted photo links, concurrency, tenant isolation, order, and cleanup.
- Media captures at 390 px are work/stage-1-screens/photo-settings.png, service-photos-dashboard.png and service-photos-storefront.png. Only local fake storage was used. The storage settings were not created or changed.

- Package 11 at 29598de passed guarded database-free and PostgreSQL checks on target e79ab5fb348351042e01d1dedccd2215. The first mocked run stopped in the new questions case because a populated textarea changed its text-based label. The accessible name is stable at 60d0595. The combined Package 12 browser run passed all 58 cases, including FAQ order, copy, navigation warning and escaped storefront text.
- Package 12 at 472dc2f passed 434 guarded database-free tests and 65 PostgreSQL tests on target b36c9456c62d94300f0c6697c4fc1d3f, plus the two app builds and all 58 mocked cases. Privacy and Terms were changed to the specified text and require founder review. Customer class availability now uses the private booking's exclusion and the same booking window as the write.
- Package 13 at ee34a68 and follow-ups passed all 62 mocked cases, including both old store URLs and replacing a private link. Two disposable PostgreSQL runs stopped on the new signup concurrency test. A later run showed 400 before reaching the name lock because this test was using only a slug with credentials. The legacy signup contract requires the entire profile when specifying a slug. Corrected at d2b2003. The next guarded suite includes this regression.

- Package 14 at 5160987 passed 434 database-free checks and 72 PostgreSQL cases on disposable target e8ddcdd3cd92679b33f7b35c75e87cfe. This confirmed the corrected concurrent signup, a dry run with no writes, exact confirmation, tenant isolation, same-phone rebooking, rollback after an error and preserving billing rows after merchant deletion. No real deletion command was run. The wording checks are separate from these backend results.
- Package 15 records the founder's staging and production steps, review points and blank phone checks in [Stage 1 founder setup](stage-1-founder-setup.md). No real phone, storage, messaging, payment, migration or deployment is claimed.
- 27 December 2026 (Asia/Calcutta), Stage 1 D2–D3, codex/stage-1. The independent read found mismatched refund help, photos before entity checks, legacy request rescheduling, and input timing or cleanup gaps. The first 88-case disposable browser run passed 83, failed three and timed out twice. The synthetic deletion runner matched a backslash rather than the international-phone prefix; the old withdrawal tests expected a button after it was hidden for an already-withdrawn booking; one old case expected the now-required optional consent checkbox to be absent. The revised tests retain the underlying privacy, cancellation, and tenant checks. The second review also bounds multipart reads, aligns the exact class cutoff, protects private-link referrers and serializes reminder cleanup ahead of merchant/booking locks. Local Ruff and the guarded database-free suite passed 464 checks. Disposable browser and PostgreSQL reruns and final checklist evidence are still open. No shared systems were changed.

- 27 December 2026 (Asia/Calcutta), Stage 1 D2–D3 follow-up. The guarded full run at db4351b passed all 88 browser cases including all thirteen journeys per viewport and reported zero global errors. Its separate local schema rehearsal passed at revision 10ac00000007. The mock run at aed6fbe passed 68 cases, including mobile navigation, payment cards, policy pages and message drafts. The aed6fbe acceptance run passed 8 of 14. Four expected the old attendance label and two expected the raw final transport result after fallback had already succeeded. The 8e0b4bc run verified these corrections at 14 of 14. The 8e0b4bc mock and PostgreSQL runs isolated additional split-window test inputs and a duplicate gallery image label, so their failures remain historical, not green.
- The repeated source review found that old requests must allow both users to choose a time inside all available windows. It also found that the copy and rule disagreed for a late payment after an unclaimed hold and for a timely claim. These now share cutoff/refund rules, including both owner rejection routes, and both cases have synthetic regressions. The affected tests are being rerun. No external activity was needed.

## 27 December 2026, Asia/Calcutta — Stage 1 completeness and final verification

- Worktree: codex/stage-1 on base 613231d. Code through c17c07a covers the twelve corrections and Packages 6–15. The independent reviewer confirmed the corrected class and legacy-request time bounds, scoped private routes, and the receipt/rejection rules. The last card copy follows the same agreed cancellation rule after the business verifies a timely receipt. The zero-amount receipt action is hidden because the API cannot record a zero payment.
- The local source-only checks at c17c07a returned 37 focused passing Python cases. The guarded PostgreSQL run 6800e4826a1a3f5174aa536185548cd9 passed the two-route legacy-request regression. Its earlier failure occurred in the fixture before the routes ran: a custom service must specify preparation hours, including zero. The candidate 940045a passed all six focused browser cases at both viewport sizes combined. The 8e0b4bc photo and window cases had a duplicate accessible image name and selected the earlier window by index. Thumbnail buttons now name themselves and the regression chooses the later window by its text.
- The checklist contains 261 requirements, with evidence links to the local source and test cases. The full and acceptance results cited above retain their original revisions. The commands in section E are run again on the resulting clean documentation-and-code commit. Their outputs and final report identities go under work/stage-1-final-evidence, browser-full, browser-mocked and browser-acceptance. The requested 390 px captures are in work/stage-1-screens.
- The local schema remains 10ac00000007. This run uses private storage doubles, synthetic contact data, and disposable local databases. Staging and production deployment, physical phone tests, provider delivery and the founder's reviews remain separate owner steps. See the [Stage 1 checklist](STAGE_1_CHECKLIST.md) and [founder setup](stage-1-founder-setup.md).

- Final candidate b0b97b4 passed the two frontend builds and type checks, Ruff, 42 SQLite waitlist checks, 465 in each guarded unit command, 78 PostgreSQL cases on the serial retry, 70 mocked browser cases, 14 acceptance cases, 51 Node checks, 115 offline release checks and the local schema rehearsal. The first build's memory error and the seven legacy payment test failures during the concurrent run are preserved in work/stage-1-final-evidence. Both commands passed when run serially on the same commit.
- The full browser run at b0b97b4 passed 86 of 88. Both viewports caught the same edge case: verifying receipt clears the hold, but if payment and customer-requested cancellation share a timestamp, the policy treated the already-recorded receipt as late. An actual unpaid hold that closes still carries its expiry. The fix uses that difference for equal timestamps. Five unit cases cover receipts before, tied and after cancellation. The final clean commit is rechecked below the preserved run through work/stage-1-final-evidence.

## 27 December 2026, Asia/Calcutta — Stage 1 staging release

- Part 1 on the isolated `codex/stage-1` worktree. The release candidate applies the approved radio and checkbox layout, the WhatsApp confirmation condition and the exact wording changes. The [staging runbook](STAGE_1_STAGING_PROMPT.md) records the approved staging targets and release order. Browser cases cover the copy, both contact states and native controls. Fresh Section E checks on the clean release commit are required before the staging preflight.
- Staging push, recovery point, schema change, deployments and smoke tests are pending Part 1 and the exact staging database-binding check. No production change is authorized by this runbook.


- Stage 1 staging Part 1 passed on the clean local RELEASE `579f73422d73173e3ed2d75c38ac06eb42e9674f`. Checks actually passed: Ruff, 42 SQLite waitlist tests, 470 direct guarded unit tests and 470 via the wrapper, dashboard and storefront types/lint/builds, 72 mocked browser checks, 78 isolated PostgreSQL checks, 88 full browser checks, 14 acceptance checks, fresh guarded schema rehearsal, 51 Node checks and 115 offline release checks. Three browser reports had zero retries, failures or global errors. Reviewed all 59 local 390 px captures, including the four new release captures. See [release evidence](../work/stage-1-staging-evidence/579f734/summary.json).
- Stage 1 staging Part 2 stopped at the database-binding check at 2026-12-27T11:46:49+05:30. Public staging API is healthy on `685c662b6c102c53ff67b578f212265ff1659bd9` and ready on schema `10ac00000006`. Neon staging independently has one Alembic row at that revision, 9 merchants and 9 bookings. Railway confirms the staging API identity and the name `DATABASE_URL` only. That does not establish the branch used by the service. No secret values were read. See [the dated audit correction](LIVE_AUDIT_STATE.md).
- No push, cloud recovery point, cloud migration, project setting, deployment or staging smoke test was performed. No alert email was sent. Only the private same-endpoint confirmation is needed to resume Part 2. Railway draft and production baseline checks remain after that gate. Tracking updates are local to the Stage 1 worktree.

## 27 December 2026, Asia/Calcutta — Stage 1 staging release live

- Parts 2–4 passed. The founder privately matched the active Railway endpoint to the approved staging Neon branch. The only pending Railway changes before cutover were the founder's two storage key settings. Published only `codex/stage-1` at `579f73422d73173e3ed2d75c38ac06eb42e9674f`. Verified staging snapshot `snap-orange-dust-axbv96aa`, 06:35:59 UTC. Applied the reviewed 06→07 SQL once in a Neon transaction on staging. SQL SHA-256 `2ed1f83493667e6fcd7e8c85041d4c4d5d6f2b2f4f95954e301c147ff2989796`. Verified all five new tables and both backfills, with 9 merchants and 9 bookings before and after.
- Parts 5–6: staging API deployment `fc2d464b-bb53-44df-b8cc-3a5d51c2bbf3` runs RELEASE; health and ready are 200, schema 07. CORS accepted both staging aliases. The owner-alert job passed configuration and a zero-item dry run, then its first automatic delivery run succeeded at 07:01:14 UTC with zero messages or emails. The staging reminder uses RELEASE with its prior dry-run command and hourly schedule. Both storage key names are live. The photo configuration and round trip could not run because the staging shell was not available to the client.
- Both Vercel Previews are READY at RELEASE and both original staging aliases now point to them. The compiled booking API and signup destinations are staging. The founder gave a narrow override to preserve the previous shared waitlist URL for this Preview branch. No waitlist form was submitted and the waitlist service and data were not changed.
- Part 7 at 2026-12-27T12:35:00+05:30: at 390 px, Studio Saanjh QA and its Appointment/Class listings and Haircut QA service load. Its staging subscription is past due beyond three days and the storefront explicitly pauses bookings. Booking form, free times, Turnstile, authenticated owner tests and real delivery are pending an unlocked founder-controlled staging merchant. No test booking, payment, photo or FAQ write was made and no cleanup is due. Release API logged no errors during the read-only smoke window. Four error-level entries occurred at one earlier timestamp; messages were not opened. No staging API Sentry DSN was present by name. Production API commit, both production frontend deployment IDs, and main still matched their pre-release baselines.
- Next: resume Part 7 as soon as Studio Saanjh QA accepts bookings or the founder approves an unlocked staging merchant they control. Release proof is in [staging execution evidence](../work/stage-1-staging-evidence/579f734/staging-resume.json), SHA-256 `5cb5551ec3eec9939c1cf40eeb2a4ae292cfe405b357626f9dc5250251b65932`.

## 27 December 2026, Asia/Calcutta — Stage 1 staging QA account

- Founder approved a separate staging QA account. Confirmed the Chrome account prefix and Step 2 before changes, then completed Stage One Test Studio onboarding. Verified public slug stage-one-test, Test Haircut (60 minutes, ₹500 at visit), Test Hair Colour (90 minutes, ₹1,500 with ₹500 advance), 10:00 AM–8:00 PM daily during onboarding, and two saved public FAQs. The Dec 30 public availability endpoint returned 19 haircut slots and 18 colour slots. No booking, payment, WhatsApp send, early-access submission or invoice action was started.
- Staged, reviewed and applied only the staging API SENTRY_DSN reference to typein-v1-reminders-staging, without reading its value. Deployment 20652981-db23-4aa9-a292-8150457922f5 succeeded on the same release. Both health endpoints returned 200 and readiness schema 10ac00000007. All four media variable names are present. No Sentry event was deliberately raised and no Sentry issue-feed claim is made.
- Four prior Railway error entries were each matched server-side to one Uvicorn INFO startup message: server process started, waiting for application startup, startup complete, and server address announced. Railway marked stderr as error. No raw log messages or customer data were copied and no code fix was needed for those entries.
- The staging file picker opened, but it could not be operated by the connected browser and the user stopped Computer Use with Escape. There were no uploads or test bookings to clean up. Studio Saanjh was read-only; its six existing booking rows and three services are intact by aggregate check, but opening an old booking in the UI remains unverified. See [the QA evidence](../work/stage-1-staging-evidence/579f734/staging-part7-qa.json). Resume in the verified Chrome profile; remaining smoke steps still need to run.

## 27 December 2026, Asia/Calcutta — Stage 1 booking smoke, paused

- On the verified staging Chrome profile, confirmed Test Haircut on Dec 30 at 10:00, including visible free times, Turnstile success, result and Copy my booking link. The owner agenda listed the booking and the message draft included the service, time, ₹500 pay-at-visit amount and private manage link. No WhatsApp send was made.
- Test Hair Colour noon and 4 pm claims were both submitted using the studio number. Copy UPI ID and Copy amount reported success. Noon was marked received in staging without paying. Rejection of 4 pm did not commit before the browser stopped. Read-only staging checks confirm it is still under review, and the explicit 4 pm availability flag is false. All three test bookings still need cleanup. Photos were skipped on request. No code or production changes.
- Three owner alert rows exist, one per tested event, each with one recorded dispatch and an email acceptance stamp. Current deployment logs contain three Resend HTTP 200 acceptances, three matching application acceptance messages and three Turnstile HTTP 200 INFO lines. Railway marked all nine INFO lines as errors because of stderr. Scoped filters found none of the test name, studio phone, account email prefix or private manage-link path. Sentry feed and inbox receipt remain unverified. Studio Saanjh Haircut QA returned HTTP 200 and remained paused; all six old bookings remain, with no updates during the test window.
- The user stopped Computer Use with Escape. Continue with rejection verification, signed-out alert deep link, customer/owner move and cancellation checks, and cleanup. Evidence: [booking smoke](../work/stage-1-staging-evidence/579f734/staging-part7-bookings.json).

## 27 December 2026, Asia/Calcutta — Stage 1 staging booking follow-through

- In the signed-in built-in browser, rejected the 4 pm Colour claim, verified the payment-not-found draft, and confirmed 4 pm became selectable again. Opened the authorized Haircut customer link, moved 10 am to 11 am, verified the new dashboard time and one accepted move-alert email, and cancelled as the customer. The customer cancellation showed confirmation with no money owed.
- Moved the noon paid-test Colour to 1 pm, checked the move draft, then cancelled at the customer's request. The dashboard and prepared message both stated the ₹500 refund. Recorded Money returned as a simulation; the database confirms refunded resolution and no refund due.
- The requested 5 pm manual Haircut slot was unavailable because an existing appointment starts at 5:30 pm. Used the nearest free 4:30 pm slot, with the studio phone and messaging consent, and cancelled with the business reason. The prepared cancellation draft did not promise a refund for the ₹0 received. The separate booking was not altered.
- Read-only staging verification confirms all four test bookings are cancelled with no refund due. No WhatsApp message was sent, no money was moved, and no code or production changes were made. Next is the signed-out deep-link handoff, then the 390 px review and Sentry check. See [staging follow-through evidence](../work/stage-1-staging-evidence/579f734/staging-part7-followthrough.json).


## 27 December 2026, Asia/Calcutta — Stage 1 final read-only staging review

- After the founder signed in privately, the protected link returned to the exact 4 pm Colour booking, reference TI-20261230-MNBGF4TJE4. The tenant detail showed Cancelled and Payment of ₹500 not received.
- At 390 px, reviewed the live storefront, Colour booking form, owner agenda and the exact booking card without submitting any forms. No off-screen controls, clipped text containers, overlap between controls or horizontal scroll were detected. The pending-payment screen was not rerun live because the last test holds are closed and the founder prohibited new bookings.
- The staging-filtered Sentry Issues page redirected to the typein organization sign-in. Issue review was not run. A fresh read-only staging check confirmed all four test bookings cancelled and zero refund dues. No booking, payment, message, code, deployment or production changes in this follow-up. See [final staging review evidence](../work/stage-1-staging-evidence/579f734/staging-part7-final-review.json).

## 27 December 2026, Asia/Calcutta — One-merchant staging alert verification

- Owner approved exactly one field on Stage One Test Studio. Independently identified Neon staging and one matching merchant. One guarded transaction set alert_phone_verified to the merchant’s current effective alert number and verified equality without returning the number. No other row or field was written by the transaction. The v1 staging job setting was left in place. Browser access was unavailable, so Settings was not observed. No test message was initiated and Meta and production were untouched. After the owner replies booked, query the new alert’s status, error and email outcome using the timestamp in [staging WhatsApp evidence](../work/stage-1-staging-evidence/579f734/staging-whatsapp-owner-verification.json).

## 27 December 2026, Asia/Calcutta — Stage One owner phone-booking alert

- Owner reported the phone booking. The staging-only merchant query found one new confirmed booking and one OWNER_NEW_BOOKING alert. The alert used owner_new_booking_v1 and was sent on attempt 1 with a provider reference present, no error code, and no fallback email timestamp. This verifies provider acceptance. Delivery and read receipts were not observed on staging. No fix, repeat send, Meta change, or production change was needed. [Staging WhatsApp evidence](../work/stage-1-staging-evidence/579f734/staging-whatsapp-owner-verification.json).

## 27 December 2026, Asia/Calcutta — Stage 1 go-live Part A

- The owner approved the exact staging and production go-live runbook. On codex/stage-1 the payment-claim handler now lets an existing valid owner-created hold be claimed without applying the daily online creation cap twice. The online creation cap and single pending-claim lock remain in place. The owner booking response exposes whether a confirmed visit has started in its business timezone; the booking card and class roster use that result. The existing attendance write and correction routes are unchanged.
- Added guarded regression cases for the owner-added advance, fourth online request, attendance at the local start boundary and future roster. Full Section E verification, staged deployment and all production gates remain to be verified. See [go-live runbook](STAGE_1_GO_LIVE_PROMPT.md).

## 27 December 2026, Asia/Calcutta — Stage 1 go-live A1–A5 complete, B1.3 held

- The exact release commit `0bd7767ca6749ef635c0771e20b1dbd07c7df4e5` passed Section E on the clean `codex/stage-1` worktree. The payment regression verified a valid existing owner-added advance after three bookings while the fourth online creation was refused. Attendance passed before, at and after the start boundary and on a future class roster. Both changed screens were reviewed at 390 px.
- Ruff, 42 SQLite, both 474-case database-free checks, 79 disposable PostgreSQL, 72 mocked browser, 88 full browser, 14 acceptance, 51 Node and 115 offline checks passed. Both frontend lint, type checks and builds passed. All browser cases passed on their first attempt without recorded browser or server failures. Disposable schema rehearsal passed.
- Pushed only `codex/stage-1`; `main` retained `7665bcf`. Staging API, both jobs and both approved frontend addresses ran the exact release. Public health, readiness at `10ac00000007`, dashboard login, test storefront and service passed. Both bundles target the staging booking API. Four error-level entries were individually matched to ordinary Uvicorn startup lines. No application errors were observed in the scoped release check. The staging owner-alert job now runs hourly at minute 10 UTC. The trial reminder schedule was preserved.
- B1.2, B1.4–B1.6 baseline captured. Production remained on `613231d` and database revision `10ac00000006`. The named Neon branch has 0 merchants and 0 bookings. The only waiting changes are the two photo storage key names on the API. Their values were never retrieved and the pending patch was left untouched.
- B1.3 stop: Railway names-only metadata does not expose a masked production database hostname for comparison. No production snapshot, migration, deployment, job or template change was made in this run. Resume with a private owner match confirmation between the production API database host and the verified Neon branch, then recheck B1 and take the fresh backup. [Go-live evidence](../work/stage-1-go-live-evidence/0bd7767/go-live.json), SHA-256 e74191f8fdf23b881e792023ebff3538a97a430726ac866c08c5b053a54d9924.

## 27 December 2026, Asia/Calcutta — Stage 1 production live, B1–B7

- The founder privately confirmed matching production endpoints. Rechecked staging and live production baselines. Neon snapshot `snap-summer-pine-axfhufey` was created on the specified production branch and independently listed at 16:18:28 IST. The exact reviewed SQL checksum matched; the one transaction succeeded. The sole schema revision moved from `10ac00000006` to `10ac00000007`, all five new tables exist, and merchant and booking counts stayed at zero.
- Production API deployment `37e1dc4b-8f15-40b7-a760-e7a48881ff1d` now serves `0bd7767ca6749ef635c0771e20b1dbd07c7df4e5`. The previous API returned 503 readiness during the planned schema-to-API handoff. The replacement returned 200 from both endpoints and passed the exact production URL settings guard. Photo storage credential names are now active. Only the approved Railway patch was applied.
- The production dashboard `dpl_4pB7nvoBa5hARQzowcuGrm9wivQX` and storefront `dpl_GaWdy2kddPNvZS6gKk4BZmMPWstb` are Ready at the exact SHA, with approved production aliases and only the production booking API in the tested bundles. All seven public pages returned 200 and the new copy was found. The API allowed both production origins, rejected an unlisted origin and returned 404 for a valid-shaped unknown photo.
- The new private production alert job passed its configuration check and zero-work read-only dry run. Its first automatic run at 16:30:38 IST succeeded, with 0 sent and 0 emailed. It runs every 10 minutes. The trial reminder successfully moved to the same commit with its existing hourly schedule and command. Meta read only: all four templates are Pending, and `owner_booking_changed_v2` is Marketing. The API and alert job use v1.
- The scoped logs showed no application error. The four API error-level entries were Uvicorn startup messages, and privacy-pattern queries returned no matches. Main and the public signup flag matched their prior values; the waitlist and landing retained their deployments. No forms or bookings were submitted and no WhatsApp message was sent manually. The founder's live walkthrough and real delivery/photo upload remain separate checks. [Production evidence](../work/stage-1-go-live-evidence/0bd7767/production-live.json), SHA-256 264ea05a68b5ec1023e1f81ed46a7a4bcb2f1da155c740c2bd1a2016907f4667.

## 27 December 2026, Asia/Calcutta — Stage 2 A1 and D

- Isolated worktree C:/Users/vinayachandran/Documents/Codex/typein-stage-1, branch codex/stage-2. Stage 1 production notes carried in 02b44e0. The byte-identical Stage 2 prompt and checklist are committed in c12a817.
- Local Docker 29.10.1 restarted. A guarded fresh Stage 1 database confirmed the exact two check names and the free-trial index. The additive migration and corresponding models are at 5be0072, with one head 10ac00000008 and one-step SQL SHA-256 157c68654e0892227ee6f5ebdadd82fe5d8e224721eb2d74f10c5a82445e4bec. Stage 2 and preserved Stage 1 rehearsals passed on separate disposable targets, with 12 Node guard tests, Ruff and 115 offline checks also passing. Privacy deletion implementation is in place and awaits the disposable route/data checks.
- Stage 2 downgrade is deliberately conservative: the clean round trip passes, and any Stage 2 records, including rows derived by backfill, require a forward fix. Stage 2 E1 is next. No remote write or deployment.

## 27 December 2026, Asia/Calcutta — Stage 2 E1 phone frame

- Committed at 54bbcdd. The launch files, offline document, responsive navigation, shared dialog, sliding active session and other-phone revocation are in place. Dashboard and storefront lint, types and builds passed. First-load dashboard JS at this checkpoint was 126,279 gzip bytes across eight files. Reviewed the three Quick add shell captures at 360, 390 and 1280 px. The fast booking form and remaining menu destinations belong to their later parts.
- The first mocked run passed 72 of 74. Both failures came from the old sign-out locator after sign-out moved into More. The focused rerun passed all four affected cases. All 11 owner session tests passed under the no-I/O guard, including expiry, refresh rotation, tenant-specific revocation and repeat action.
- D4 deletion remains indexed for verification on a disposable PostgreSQL run. No remote actions.

## 2026-12-27 20:23 IST | Stage 2 E2–E4 local progress

- Worktree typein-stage-1, branch codex/stage-2. Today and the calendar/detail packages passed the guarded API suites (80 and 81 tests) and focused desktop/mobile browser checks, including the detail More sheet.
- Quick add and repeat visits are in 156e765 and 7038b20. Guarded PostgreSQL run ad235bba83ae56a1896cfbe2fd37beca at 7038b20 passed 83 checks. Both front-end lint, types and builds passed. Four focused mocked phone/calendar cases passed. The prior Quick add run had 82 passes and one 400/422 test expectation failure. The API's established response is 400 with VALIDATION_ERROR.
- The checklist keeps dependent pieces open, including household and plan integration, final Quick add behavior, and the complete Stage 1 regression matrix. Continuing with E5 before F/G. No staging or production changes.

## 2026-12-27 20:34 IST | Stage 2 E5–E7 local progress

- E5 household and capacity checkpoint 63a4690. PostgreSQL run 8afcabd81b9726e5b7630cdc7c067e4b passed 84 including exact last-seat concurrency, price, and tenant household checks. No-I/O focused checks 13 passed. Both front-end builds passed. Final screenshots and dependency checks remain open.
- E6 finish visit checkpoint 1170504. Guarded run b8dce2721aa15213f6bb8df9123c3f90 passed 85 including idempotent payment, undo and void consistency. Initial dashboard type-check exposed two event handler types after adding Quick add seeds. Both are corrected in the subsequent E7 worktree, with builds to verify. Plan ledger behavior still depends on E8.
- E7 local source connects follow-up links, service notes, household permissions and review drafts. Provider sends are not part of this path. The final rehearsal, required Stage 1 journeys and staging rollout remain open. No remote or shared database changes.

## 2026-12-27 21:02 IST | Stage 2 E7–E12 local checkpoints

- E7 client-wide permissions passed guarded PostgreSQL run e5497676584d96b92f0c94e2d11f09ee (86). It replaced the synthetic fixture's booking-only permission with client consent. The earlier run at 4eea8a7 was 84 passes and one stale fixture failure.
- E8 plans and private booking passed 88 guarded checks, run 11b49e0aeecbe087a8aa624c5bdcdc99 (d1b637c). E9 workshop and roster passed 89, run d294267daed18323ce8bd803fde282ab (7ce6ef1). E10 follow-up and consent-filtered counts passed 90, run 74e615c729b0917ebaf7bf654aa58ec2 (479ce18).
- E11 room concurrency and closure preservation passed 92, run 28b5c55697b838961ea2c26cd78d6869 (cbe7359). E12 share text from real openings passed 93, run e0aac09c6c8ac7e098c38ffeb020f6a0 (711cd53). Dashboard and storefront lint, type checks and builds passed at each of those checkpoints.
- The checklist remains open for final journey and layout coverage, exact action and role matrices and dependent screens. Stage 2 is local in the typein-stage-1 worktree on codex/stage-2. No Stage 2 push, provider mutation or staging release.

## 2026-12-27 | Stage 2 E13 and E14 local verification

- E13 at 12ea5e0 passed 93 guarded PostgreSQL checks, two focused no-I/O tests, and both frontend lint, types and builds. The business words and settings still need the final browser journeys.
- E14 at 9f9ef66 passed 94 guarded PostgreSQL checks (183556907085961add3bb2e1a44eddcd), including every mounted protected route, CSRF, shared lockout, recovery, sliding expiry and a sessionless-token refusal. Both frontend lint, types and builds passed on the same screen code. The first guarded run passed 93 checks and failed one cookie recovery test because its fixed origin was outside the guard's allowlist. The test now uses the configured origin and still verifies the refusal without CSRF.
- Worktree typein-stage-1, branch codex/stage-2. Browser PIN workflow and final security and release checks remain open. No shared database, deployment or provider changes.

## 2026-12-27 | Stage 2 E15 local verification

- E15 at a8ed642 passed 96 guarded PostgreSQL checks (3477321d84057487b906f46c8f84b110), including deduplicated morning alerts in local time, empty and late windows, the owner email retry with one idempotency key, and fallback content cleanup. No test sends reached a provider.
- Read the two approved Meta template names in the specified account. Neither English template was present. The connector produced two exact previews and explicitly requested confirmation after the previews. No submission, template changes or messages. The provider step remains open.
- Worktree typein-stage-1, branch codex/stage-2. Continue with E16. Final local checks and staging remain open.

## 2026-12-27 | Stage 2 E16–E17 local checkpoints

- E16 code at 6624b2c built both frontend surfaces. Its initial guarded run had 97 passes and one synthetic second-merchant collision. The fixture used the same merchant identity. The follow-up test uses a separate merchant and asserts isolation in both reports and exported rows.
- E17 at 42a4cb5 passed 100 guarded tests on disposable PostgreSQL (45b55f636080ca4b491c333533efb8c1), including the corrected E16 case, import validation and duplicate submission, permission removal and cross-merchant refusal. Dashboard and storefront lint, types and builds passed. The upload is read into bounded memory. An Excel formula without a cached value is refused, and formulas are never evaluated here.
- E18 and later verification remain open in typein-stage-1 on codex/stage-2. No shared database, template submission, push or deployment.

## 2026-12-27 21:33 IST | Stage 2 E18–E20 local work

- E18 reached 101 passing guarded PostgreSQL tests at 86bc8e5 (c16cc807f6b60e53370392fee1be7f1a). The earlier guarded run at bbb6cff passed 100 and found a stale merchant in the setup test override. The corrected test reads the merchant again on each request. Both frontend lint, types and builds passed for the E18 screens.
- E19 source at 3b73f05 adds a shared availability read used by the storefront, the seven-day strip and private booking details. Section E20 owner guides and endpoint documentation have been updated.
- Worktree typein-stage-1, branch codex/stage-2. E19 frontend checks passed. Its disposable suite passed 101 cases and flagged a test closure fixture that omitted required schedule fields. Section F and Section G remain open. Meta connector confirmation and its status remain separate gates. No Stage 2 staging or production change.

## 2026-12-27 21:59 IST | Stage 2 F regression verification

- Worktree typein-stage-1, branch codex/stage-2. The first F pass at 05cfa16 passed 102 PostgreSQL checks and found 53 regressions in the database-free suite. Updated synthetic records and queries to match persisted settings, class seat counts, consent and money entries. The next passes went from 476 to 478 database-free tests, with the Stage 1 assertions retained.
- At 9df23a5, 103 guarded PostgreSQL checks passed (local run `4b995f8a2d21cae0d715766bd3a19cb0`), including the last plan session race and the exact, idempotent payment-claim decision from Today. The separate waitlist suite passed 42 checks, the Node suite passed 51 after the Windows child-process permission refusal, and the release gate passed offline alignment, reviewed template defaults, point-in-time SQL and 117 local checks. Deployment variables remained unverified by the intentionally credential-free gate.
- Both application builds passed, and the first-load dashboard script references totalled 133,029 gzip bytes for that build. The mocked browser run still found three failed paths per viewport: the Quick add payment control name, the phone checkbox flex wrapper and an old Agenda locator that needed the new Follow up route. Retained its report in `work/browser-mocked-history/9df23a5`. These fixes and the new clinic privacy checks require another guarded run. No RC, push, migration, provider send or staging release.

## 2026-12-28 10:12 IST | Stage 2 final review and staging preflight

- Worktree typein-stage-1, branch codex/stage-2. Guarded local PostgreSQL passed 115 tests at 1723fe2 (5afcc67ba19eb0625b0ea1570fa0f29f). The Stage 1 and Stage 2 schema rehearsals passed at 9be6ccc (1e9ef6148b68a4ff2b83cea75912b67c and f8d16722a4bb33959aa616d26e009d75). After Docker Desktop was started, the local checks used the existing bound engine and guarded disposable databases. The 478 database-free checks, 42 isolated waitlist checks, 51 Node checks, both frontend type checks and offline release gate passed. The dashboard entry totaled 133,717 gzip bytes at this checkpoint.
- The 9be6ccc browser baselines are retained: mocked 75/76, full 111/118, acceptance 12/14. All 26 Stage 1 journey executions passed. Quick add took four interactions and 0.77 seconds on desktop and 1.00 second on mobile in the full run. The browser checks found an old consent expectation, schedule-sheet reset timing, an overlong payment-card test, and two plan tests that navigated before the payment finished saving. A guarded read verified both monthly payments and both ten-session payments had each written exactly one ledger entry. The 360 px picture also exposed overflow from a long name and large payment tag at 200% text size. The latest changes address these failures and add the missing owner screen for changing a student's class batch. Final test results are still separate from this checkpoint.
- Read-only staging preflight showed all three Railway services run Stage 1 at 0bd7767 with no draft or issue, and Neon staging still has sole revision 10ac00000007 with 10 businesses, 8 customer records and 18 bookings. The designated test store exists once and has a current trial. The three relevant production Railway services and the active production Vercel deployments do not follow codex/stage-2. Vercel returned no production deployment for that branch. The three existing Preview values were validated as public staging settings and the fourth is the already approved shared waitlist URL. Neither of the two new Meta templates exists yet. See [read-only evidence](../work/stage-2-evidence/staging-readonly-20261228.json). No Stage 2 push, snapshot, shared migration or deployment in this checkpoint.

## 2026-12-28 10:51 IST | Stage 2 calendar review and template verification

- Worktree typein-stage-1, branch codex/stage-2. At 6519e17, the full browser suite passed 120/120 with zero diagnostic failures, including the ten-session, attendance, and all Stage 1 journeys. Quick add was four interactions, 0.766 seconds on desktop and 1.033 seconds on mobile. The dashboard entry measured 133,764 gzip bytes at that commit. Both apps built. Guarded PostgreSQL passed 116, the separate schema rehearsals passed, and the required lint, waitlist (42), no-I/O (478), isolation (478), Node (51) and offline release gate (117) checks passed. The waitlist run initially lacked its local CORS fixture. Repeating with its expected origin passed. The archived previous mocked and acceptance runs retained failures because they still asserted the old compact booking list instead of the new selected-day view. The updated checks retain the private reference, delayed refresh, cancellation and tenant-boundary assertions.
- Fresh review connected the booking calendar to the same visit and class list as Today, put the month beside the selected day on desktop, and exposed the class roster when there are no bookings. The new source also groups secondary plan/follow-up actions and locks a booked plan after its slot and before writing the customer. The final clean test matrix remains a separate gate.
- Meta accepted the two exact, owner-confirmed copies in English as Utility. Both were Pending in the successful read-back, which matched both bodies and buttons. See [Meta evidence](../work/stage-2-evidence/meta-stage-2-verification-20261228.json). No WhatsApp message was sent. The release selectors remain v1 and false. No staging push, migration or deployment at this checkpoint.

## 2026-12-28 11:47 IST | Stage 2 release and verification checkpoint

- Worktree typein-stage-1, branch codex/stage-2. Only e2ed6a1f54a5d7d6e164d5d81222c4dd72d94327 was pushed. The exact clean commit passed 120 real local viewport tests, 94 mocked and 14 acceptance without retry, global or diagnostic failures, plus 117 disposable PostgreSQL tests and both schema rehearsals. Lint, both frontend builds and explicit types, 478 isolated unit checks, 478 isolation checks, 42 waitlist, 51 Node and 117 offline release checks passed. First-load dashboard JavaScript 133,760 bytes gzip. Returning Quick add four interactions, 1.222 s desktop and 1.277 s mobile. [Local evidence](../work/stage-2-evidence/stage-2-local-release-candidate.json).
- Stage 2 updated only staging database revision 07 to 08 after confirming snapshot snap-purple-pine-axajmh4u. All 49 statements applied in one transaction. Counts stayed 10 businesses, 8 customers, 18 bookings. Backfill verified 12 named people and 2 matched money entries, with no ownership, source or consent mismatches.
- Railway API 5bfdd9e0 and both jobs pinned to e2ed6a1. Public health and readiness/CORS verified. Exact Dashboard and storefront Vercel Previews READY and stable staging aliases checked. Preview compiled values use the staging booking API and the approved unrelated shared waitlist endpoint. No form submission or production change.
- Owner alert configured v1 and day WhatsApp false. Configuration report succeeded; read-only dry run found zero due, fallback, reminder, morning and report items. The deployment finished after the ordinary hourly minute. One date-limited automatic staging run was scheduled for 28 Dec 06:22 UTC; confirm its result and restore the original hourly schedule. No manual send. The interactive studio tab was inaccessible, so the founder was asked once to sign in privately and reconnect the browser. No G.7 test data entered. [Deployment evidence](../work/stage-2-evidence/stage-2-staging-execution-20261228.json).

## 2026-12-28 IST | Stage 2 staging continuation and Docker recheck

On the codex/stage-2 worktree, staging owner-alert configuration and no-send dry run passed. The scoped automatic delivery run at 06:25 UTC recorded all counters zero. The original hourly schedule was restored and deployment 77d2593c succeeded at e2ed6a1 with no staged changes. Neither WhatsApp selector changed.

The Stage One Test Studio owner session was verified. Returning Quick add, the two-hour closure and a nine-visit repeat series with one excluded conflict were exercised. A scoped staging aggregate confirmed all nine repeat visits and both temporary appointment tests were cancelled and two future fixtures remained confirmed. The class and two offers were created. Twenty synthetic students imported, and the class reached 22 seats with a one-time and free-trial booking. Monthly renewal advanced the paid date to 27 January. The three-seat workshop and ten-session plan succeeded through simulated payment review, and an included visit booked. A walk-in, cash, four-week follow-up and a no-show passed. The appointment payment attempt reached the configured public phone limit. Staging attendance, remaining checks and final privacy scan are separate. The owner reports setting and locking the test PIN privately. The repeat and client tests did not use any external payment or manually send messages.

The import test showed a data-rule discrepancy: the owner import accepted 20 people on one approved test contact although public booking enforces a maximum of ten active people for a contact. Evidence and resolution remain open. The owner requested a docs-only commit followed by guarded Docker backend and Stage 2 schema checks, without pushing. See the [checklist](STAGE_2_CHECKLIST.md).

## 2026-12-28 16:05 IST | Stage 2 Docker recheck and signed-in closeout

- Worktree typein-stage-1, branch codex/stage-2. Docs-only checkpoint 09becbf preceded the requested Docker checks. Linux Docker Desktop engine 29.10.1 was reachable. The existing guarded backend command passed 117 tests on disposable target 5f9c7456c51d22eb17b61b92ed6dda89. The Stage 2 rehearsal passed separately on e06ea6d18fd3a63e4cf314d382a19768. Both returned zero. The initial invocation lacked the interpreter setting and was repeated with the existing Python dependencies. Docker storage and the backup were untouched. No push.
- G.6 and G.8 verified. G.7 seven staging journeys passed on the signed-in desktop studio session. Salon advance remains open after both approved contacts hit the public booking cap. Staff completed a booking while locked, while Money, UPI and CSV export required the PIN. Yoga attendance saved 22 present, workshop saved two present and one absent, and the session plan dropped from ten to nine, then eight. The owner import was observed accepting 20 people for a shared test number even though public booking limits new people to ten per number. The inconsistency remains open.
- The class and both offers remain in the test studio. Scoped aggregate verified exactly two new confirmed future visits, zero other open or unsettled new test bookings, 12 cancellations, five completed visits and one no-show. The temporary hours were removed. Bounded Railway log scan found zero indicators of names, phone numbers, PIN values or private URLs. Seventeen error-level API records were 14 successful HTTP calls and three Resend acceptances. Three staging owner alerts were accepted by Meta in normal app flow and three email-only owner alerts were accepted by Resend. No manual WhatsApp action or real payment.
- Checklist 264/309, including eight production items. All 72 saved local images were viewed, but exhaustive states, keyboard coverage and the complete D/E audit remain open. Next: finish the salon advance scenario with an eligible test contact, resolve the active-person limit mismatch, and close the remaining evidence before a production gate. [Staging evidence](../work/stage-2-evidence/stage-2-staging-execution-20261228.json).

## 2026-12-28 21:09 IST | Stage 2 RC2 staging release

Worktree typein-stage-1, branch codex/stage-2. RC2 `19683ac28e4ea5f36eac4c6d811a542b331d38ff`. Closeout 2 and 3 implemented and committed. The high-risk review corrected refunded-receipt voids and the private-plan date at hydration. The same clean candidate passed 156 disposable PostgreSQL, 489 database-free and isolation, 42 waitlist, 51 Node, 117 offline release, 94 mocked, 124 full and 14 acceptance checks, both schema rehearsals, both frontend builds and type checks, and lint. Browser reports record zero retries, global errors or diagnostics. Installed Docker recovered in place and neither its storage nor the backup was moved. Production bundle hash remained 157c68654e0892227ee6f5ebdadd82fe5d8e224721eb2d74f10c5a82445e4bec.

Before the single approved push, no production service or production Vercel deployment was on the Stage 2 branch. Published only codex/stage-2 and verified main and Stage 1 references stayed the same. Staging API and both jobs are SUCCESS on RC2. The two exact Preview builds were READY and verified at the existing aliases, with the staging booking API and previously approved shared waitlist URL. Public health, ready revision 10ac00000008 and CORS passed. No SQL or production mutation. Alerts retain v1 and day WhatsApp false.

Checklist 320/338. Next are the staging salon advance with temporary 5-to-10 cap and restoration, the five RC2 staging regressions, excess test-person cleanup and final logs. Seventy-eight local screenshots viewed; a real operating-system keyboard and exhaustive per-line D/E review retain separate verification status. Meta Utility statuses: booking-changed v3 and day summary Pending, the three other reviewed owner templates Approved. [Evidence](../work/stage-2-evidence/stage-2-closeout-20261228.json).

Before staging acceptance, the four API error-level records matched Uvicorn startup messages. Targeted queries found no traceback, internal server error, or chosen private-header/path markers. The final post-journey scan is still owed. The signed-in built-in browser confirmed Stage One Test Studio and the store showed both offers and the test class. Booking rules require a private owner PIN unlock. No booking-limit change, new test booking, real payment or manual message at this checkpoint. After the founder unlocks, use the 15-minute window for Booking rules and the protected import/timetable steps, and restore the old limit before leaving Settings.

## 2026-12-28 21:38 IST | Stage 2 RC2 staging journeys complete

Worktree typein-stage-1, branch codex/stage-2. The deployed and tested code remains 19683ac28e4ea5f36eac4c6d811a542b331d38ff. After the founder privately unlocked Settings, all six staging journeys passed in Stage One Test Studio. The temporary cap of 10 permitted the 30 December salon test, then 5 was saved and independently verified on reload. The ₹500 test claim was accepted, cancelled and marked returned without a transfer. The imported monthly plan advanced from 31 December to 31 January and its fictional cash receipt was reversed for cleanup. The first unpaid plan hold expired on the real clock and the same person and offer produced a replacement; both requests were verified Declined in the owner list after cleanup. The plan-funded haircut appeared as Confirmed for customer and owner, with one correlated Meta messages HTTP 200 log row, then was cancelled with no refund task. The import preview accepted ten and refused the eleventh. The existing class now has one Mon/Wed/Fri group shown in owner and public plan views.

Twelve old synthetic people and the temporary renewal person are inactive. The temporary renewal plan was ended. Both original visits remain confirmed, and the class and both offers remain. The final scoped log search through 2026-12-28T16:07 UTC detected no targeted application or delivery error or selected private-data marker. Meta Utility statuses were read again and stayed Pending for v3 and the day summary, and Approved for the other three checked templates. No additional source push, migration, production operation, real payment or manual message.

Checklist 326/338. Staging journeys and cleanup are complete. Eight production items and four entries for the two remaining local-review proofs stay open: real system-keyboard observation and exhaustive D/E evidence mapping. Production remains gated. See [sanitized evidence](../work/stage-2-evidence/stage-2-closeout-20261228.json).

## 2026-12-28 23:34 IST | Stage 2 production approval and Part A

Worktree typein-stage-1, branch codex/stage-2. The founder explicitly wrote GO LIVE and reported the real-phone keyboard test passed. The Stage 2 production prompt was saved and all 261 existing D/E entries were paired with an RC2 source and a named test or staging result. Reviewed the unnumbered requirements and repaired E7.rule.4. No release-blocking defect was identified in the review. Uppercase labels in the plan receipt method menu are a follow-up. Staging and source stay at 19683ac28e4ea5f36eac4c6d811a542b331d38ff. Next is production preflight, including a names-only database-setting continuity check. No production change at this checkpoint.

## 2026-12-28 23:54 IST | Stage 2 RC2 production live, scheduled proof pending

Worktree typein-stage-1, branch codex/stage-2. Approved RC2 19683ac28e4ea5f36eac4c6d811a542b331d38ff now serves the production API, dashboard and storefront. Confirmed Neon snapshot snap-damp-grass-ax8xpbho. The single 49-statement 07-to-08 transaction preserved 1 business, 0 customers, 0 bookings, 0 payments and 0 message records. D3 checks were clean. The first failed readiness sample was 18:10:20.598 UTC, and RC2 became publicly ready at 18:12:20.179 UTC.

Both jobs passed their read-only dry runs with all counts zero. Their original commands and schedules are restored on exact RC2, with no pending release changes. The final check is the first normal cron execution of each restored job. Both Vercel production builds and the public aliases are on RC2. The public read-only smoke verified availability at 390 px and signed-out owner routes. There are no published plans in the existing store, so the plans section is correctly omitted. No form was submitted.

Production now uses the RC2 source from codex/stage-2. Do not push that branch again without new founder approval. Use a new branch for later work. [Release evidence](../work/stage-2-evidence/stage-2-production-rc2.json).

## 2026-12-29 00:44 IST | Stage 2 production verification complete

Worktree typein-stage-1, branch codex/stage-2. Final checklist 338/338. RC2 19683ac28e4ea5f36eac4c6d811a542b331d38ff is live on all five production targets. Backup snap-damp-grass-ax8xpbho is confirmed. One guarded migration 07 to 08 preserved 1 merchant, 0 customers, 0 bookings, 0 captured-booking ledger entries and 0 messages. All D3 checks passed. The public readiness interruption was observed from 2026-12-28T18:10:20.598Z to 2026-12-28T18:12:20.179Z, 119.6 seconds.

Both no-send dry runs passed. The owner-alert job's first scheduled delivery log is 2026-12-28T18:31:27.363Z (all counters zero), and the trial-reminder job's is 2026-12-28T19:12:42.580Z (all counters zero). Railway marked both schedules successful. Their existing normal commands and schedules remain restored. The owner-alert templates stay on v1 and owner-day WhatsApp stays off.

The public pages, install files, signed-out owner routes, live class opening at 390 px and post-readiness CORS passed. The sole store had no public plan offers, so the section was omitted. The sole combined runtime check found zero scoped exception/privacy markers or post-ready Railway 5xx, and zero Vercel runtime error/fatal groups. Thirty old-API readiness warnings were confined to the expected schema handoff. Main, Stage 1 and staging Preview aliases are unchanged. Waitlist, landing, signup flag, GoDaddy, Razorpay and Meta were preserved. No production form was submitted and no WhatsApp message was sent by hand.

Production now uses codex/stage-2 at the pinned release. Do not push this branch without fresh founder approval. Later work starts on a new branch. The founder still owns the production phone walkthrough. See [release evidence](../work/stage-2-evidence/stage-2-production-rc2.json).

## 2026-12-31 IST | Release 4 built locally

Worktree typein-release-4, branch claude/release-4, from Release 3 commit 39c9185. Not pushed. Staging, production, Meta, Railway, Vercel and Neon unchanged. Source: [prompt](RELEASE_4_PROMPT.md), [checklist and decisions](RELEASE_4_CHECKLIST.md).

- Database: migration 10ac00000010 with production, staging and rollback SQL. Six new tables, one wider check. Applied only to disposable local databases.
- Instagram comment to DM: page, webhook, backup check in the 10-minute job, token refresh, deletion callbacks, and the [App Review package](INSTAGRAM_APP_REVIEW.md).
- Customer WhatsApp messages: connecting the owner's own number, five texts, automatic sending with retry, delivery status, STOP, Settings section, Today card, booking line, and the short address `/m/` on the store.
- Both switches are off by default. With them off, both features are hidden and drafts work as before.
- No test called the real Meta. The real connection, approval of the texts and real delivery are not checked.

Checks on code commit 29d2eee: lint and types of the API, owner app and store, 539 database-free tests, 42 waitlist tests, 56 node tests, release gates, 162 mocked, 188 full and 14 acceptance browser tests, and the Stage 1, Stage 2, Release 3 and Release 4 schema rehearsals passed. The 354 database tests passed on fcc8f8b, which adds only a document. Their first official run stopped at the script's 10-minute limit while other checks ran beside it. Alone it needs 8 minutes, so run it alone.

Not checked: the real Meta connection, text approval, delivery, Instagram review, staging and production.

Next: ask the founder to push claude/release-4. Staging waits until Release 3 is live and needs its own yes. Clicks for the founder: [WhatsApp](WHATSAPP_CONNECT_SETUP.md) and [Instagram](INSTAGRAM_APP_REVIEW.md).

## 2026-12-31 IST | Release 4: separate Instagram app

Worktree typein-release-4, branch claude/release-4. The founder confirmed that the WhatsApp billing currency is INR, that Release 3 is not live yet, and chose a separate Instagram app under the same verified business. The WhatsApp app stays untouched.

- [Instagram App Review](INSTAGRAM_APP_REVIEW.md) now goes from creating the new app to submitting it.
- Correction: Meta signs Instagram webhooks with the App Secret of the app itself (App settings > Basic). With a separate app typein had no setting for it, so calls would have been refused. New optional setting `INSTAGRAM_META_APP_SECRET`. The secret of the WhatsApp app is no longer accepted for Instagram.
- Checks: 30 Instagram database tests, lint, 539 database-free, 42 waitlist and 56 node tests, and the release gates. The full database, browser and rehearsal runs were not repeated for this small change. They run again on the exact commit before staging.

Next: wait for "Release 3 is live". No staging, production or Meta change was made.

## 2027-01-01 IST | Release 4: why the store preview failed

Worktree typein-release-4, branch claude/release-4. Vercel was only read. Nothing was changed there.

- `take-india-storefront` failed at 0917472 and 5f52a6f in `check_release.cjs`, before the build began. It named `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_TURNSTILE_SITE_KEY` and `NEXT_PUBLIC_WAITLIST_API_URL`. The store has these Preview settings per branch, and `claude/release-4` has none. The general Preview value of `NEXT_PUBLIC_API_URL` is not the staging address.
- `take-india-dashboard` is READY at both commits. Its general Preview value of `VITE_API_URL` passes the check, so it needs nothing.
- With the three values of `claude/release-3`, the unchanged check and the full store build pass locally.

Next: the founder adds the three settings for Preview and this branch only. Then a new preview build must be READY before staging is used.

## 2027-01-01 IST | Release 4: both previews are Ready

The founder added the three store settings for Preview and `claude/release-4` only. Commit b77459e was pushed to `claude/release-4` only. Staging and production were not changed.

- `take-india-dashboard` and `take-india-storefront` are READY at b77459e as Preview. The unchanged release check passed in the store build.
- The served public files name only the staging booking API. The production API address is not in them. The store's waitlist setting is the shared live waitlist, as in earlier previews.
- Staging refuses browser calls (CORS) from the two new branch addresses. It accepts only the two fixed staging addresses. This is expected: at the staging release those two addresses are moved to the new previews.
- Not tested: sign-in and booking in these previews. That needs Release 4 on staging.

Next: wait for "Release 3 is live", then ask once before staging.
