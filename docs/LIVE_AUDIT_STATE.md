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
