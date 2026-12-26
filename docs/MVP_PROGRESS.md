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
| 3 | INR only, monthly ₹1,499. No in-repo PDF generator found for a glyph change | Currency review and subscription tests |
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
