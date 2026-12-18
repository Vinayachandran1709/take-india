# Full-local E2E recovery checkpoint

**Current18 December:** original38/38 passed at9bc5c26; later navigation/added-acceptance work is tracked in the canonical current matrix. Historical one-run owner checkpoints below are superseded. Use mvp-owner-release.md for the current release handoff.

**Standing local automation supersedes the manual local checkpoints below (17 December).**
The direct human instruction in coordination chat01a27a62-4fdf-7b82-b4f2-56dd1b0716b7 and canonical
AGENTS.md/LOCAL_AUTOMATION_AUTHORIZATION.md authorize automated fresh disposable-local setup/schema/test/fix cycles.
Per-run SHA/schema/container provenance and empty-target guards remain; no owner CMD relay is needed.
`e2e/standing-local.cjs prepare full` creates a uniquely owned loopback-only target and initializes only the
sealed reviewed local schema, then records a separate standing manifest. The exact existing owner full candidate
may be adopted once if empty. Original/diagnostic targets and every failed resource/report remain preserved;
old one-run approval files are never rewritten. Shared DBs, push/deploy/provider/real delivery/finance remain excluded.
The historical manual instructions below are evidence, not new per-iteration approval requirements.

17 December 2026, Asia/Calcutta. Worktree:
`C:\Users\vinayachandran\Documents\Codex\typein-v1-mvp`, branch `codex/v1-mvp`.
Canonical progress/evidence remain in the underscore worktree's MVP_PROGRESS.md and LIVE_AUDIT_STATE.md.

## Current checkpoint after the one approved diagnostic

The owner-approved `13b60c03af29728e00fcbacfee14cc69d7765a96` diagnostic ran **once** on
`7b4ad356d245a121dfb4192736a3ccd49567f00bfcf279f5ca2b56c612a088f4`. Result: **0 passed / 1 failed**.
Its first failure is `onboarding.identity`, HTTP500 instead of200, helpers.mjs:28. Cleanup failures: none.
Safe server evidence: MissingGreenlet, then ValidationError at onboarding.py:50; SQLSTATE not present.
This is earlier than first-service creation and does not establish a common cause for all38 original failures.

The diagnostic and source identify synchronous merchant serialization after identity commit. The model's
SQL-expression updated_at is expired by the write, even with expire_on_commit=False. A database-free
unbound-ORM reproduction produces the same500; explicit awaited refresh before the common onboarding
response builder fixes it. The regression covers identity, first-service and finish responses, preserves
all assertions, and uses no engine/database/network. The exact new reviewed SHA is in the canonical
tracker/final report; neither database has been run against changed code.
The async refresh approach follows [SQLAlchemy's implicit-I/O guidance](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html#preventing-implicit-io-when-using-asyncsession).

Safe evidence: `work/browser-diagnose/results.json|html`, archived byte-identically at
`work/browser-diagnose-history/13b60c03af29728e00fcbacfee14cc69d7765a96/f900da573adae8c8e95647d95360b05a83394f67bb16572e0f95b941e9a8e4c6/`.
The diagnostic target/data and original failed target/data must stay preserved. The one diagnostic
authorization is consumed; do not rerun or reset either target or edit its approval file.

### Next owner checkpoint: final clean full-local target

Review the explicit-refresh fix/new SHA and initialize the separately guarded full target.
Use Windows CMD without inherited real provider/database credentials; stop after any failed command.
Schema content/hash is unchanged and already reviewed; the owner applies it to this fresh target.

```bat
cd /d "C:\Users\vinayachandran\Documents\Codex\typein-v1-mvp"
git status --short
git rev-parse HEAD
certutil -hashfile "docs\migrations\mvp_disposable_full_schema.sql" SHA256
docker run --name typein-mvp-e2e-full --label typein.disposable=mvp-e2e-full -p 127.0.0.1:54331:5432 -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_USER=typein_e2e -e POSTGRES_DB=typein_mvp_e2e -d postgres:18
set "TYPEIN_FULL_CONTAINER_ID=PASTE_NEW_64_CHARACTER_ID"
docker exec "%TYPEIN_FULL_CONTAINER_ID%" pg_isready -U typein_e2e -d typein_mvp_e2e
node e2e\local-target.cjs check-empty full "%TYPEIN_FULL_CONTAINER_ID%" && docker exec -i "%TYPEIN_FULL_CONTAINER_ID%" psql -X -U typein_e2e -d typein_mvp_e2e -v ON_ERROR_STOP=1 < "docs\migrations\mvp_disposable_full_schema.sql"
docker exec "%TYPEIN_FULL_CONTAINER_ID%" psql -X -U typein_e2e -d typein_mvp_e2e -tA -c "SELECT version_num FROM alembic_version ORDER BY version_num"
```

Expected: clean reviewed SHA, full-schema checksum below, accepting connections, EMPTY_TARGET=PASS,
SQL COMMIT and sole revision9e72b1a430c6. No test data yet. Provide the new full64-character ID and
explicitly authorize one full run for the exact new reviewed SHA/schema/target. Only after approval:

```bat
node e2e\local-target.cjs authorize full "%TYPEIN_FULL_CONTAINER_ID%" 9CDFED0173DA15190885C91AD8F3453C6D4E00C00A49AA78F7E80D1857481223
set "TYPEIN_E2E_PYTHON=C:\Github_folder\take-india\backend\.venv\Scripts\python.exe"
node e2e\run.cjs full
```

Prepared, NOT EXECUTED. Required acceptance remains38/38 actual checks with no skips/retries;
a new failure requires its own diagnosis/fix/authorization, never a blind rerun. Provider/physical/pilot gates remain separate.

## Verified finding and preserved evidence

The original approved commit was `3c59a26024078ce0f437cba0e61aeea0288de800`.
Its real local run failed all 38 checks, with no skips/retries. Synthetic signup/identity reached
PostgreSQL, but services/bookings remained zero. That does not demonstrate all failures have one cause.
The confirmed reporter defect was the latest step replacing the original failure location during cleanup.

The original reports remain at `work/browser-full/results.json|html`. Byte-identical copies are retained at:
`work/browser-full-history/3c59a26024078ce0f437cba0e61aeea0288de800/72b3356cadd6d47c50968380a13fff802813bec25e2ed64d494e2a17685ccde8/`.
Future full runs archive these sanitized artifacts before Playwright cleans its output directory.

**Preserve container `4a532f97fe444c7655051a491438742245fa3eb624608a362876a1d64c78a351`
and its data. Never reset/truncate/migrate/stop/remove it.** Its original approval file is retained,
not edited/rebound. Recovery code excludes its name/label/port. No Docker/DB command was executed
while preparing this recovery change.

## Scoped diagnostic change

The reporter retains failed leaves using supported onStepEnd events, scoped to each TestResult attempt.
At onTestEnd it resolves parent annotations, which arrive after the leaf failure. Original and cleanup
failures remain separate in JSON/HTML. Raw exception text, request data, dynamic URLs, titles, headers,
tokens and SQL are not exported. Only static phase/route/category/file identifiers and bounded line/status
numbers are allowed. Global errors still fail the report.

The full helper records actual/expected HTTP status without response bodies. A test-runner-only observer
captures allowlisted exception classes, SQLSTATE and application source line through existing error-reporting
and SQLAlchemy error events. It changes no application API, auth, database query/transaction, business policy
or production image. The separate nonce-protected local control surface returns only that sanitized diagnostic.

Static trace compared browser/API first-service fields with FirstService/ServiceValues validation, session/CSRF
dependencies, merchant lock, service flush, optional teacher/hours, commit and reviewed schema constraints.
Existing DB-free onboarding tests pass. **No application root cause is established yet; no application fix is claimed.**

## Historical diagnostic checkpoint — executed once; do not repeat

The canonical tracker/final handoff identifies the exact new reviewed code SHA. No DB execution is authorized
until the owner approves that SHA, this schema checksum and the new exact container ID. Schema content is unchanged:

`9CDFED0173DA15190885C91AD8F3453C6D4E00C00A49AA78F7E80D1857481223`

Use Windows CMD without inherited provider/database credentials. Confirm the clean reviewed code SHA first.
The owner applies the existing reviewed schema; the agent never applies migrations, even locally.
Stop after any failure. Do not substitute a container, edit an approval file, or continue to another database.

```bat
cd /d "C:\Users\vinayachandran\Documents\Codex\typein-v1-mvp"
git status --short
git rev-parse HEAD
certutil -hashfile "docs\migrations\mvp_disposable_full_schema.sql" SHA256
docker run --name typein-mvp-e2e-diagnose --label typein.disposable=mvp-e2e-diagnose -p 127.0.0.1:54330:5432 -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_USER=typein_e2e -e POSTGRES_DB=typein_mvp_e2e -d postgres:18
```

Copy only the new full 64-character container ID. Wait for accepting connections, then run the guarded owner initialization:

```bat
set "TYPEIN_DIAG_CONTAINER_ID=PASTE_NEW_64_CHARACTER_ID"
docker exec "%TYPEIN_DIAG_CONTAINER_ID%" pg_isready -U typein_e2e -d typein_mvp_e2e
node e2e\local-target.cjs check-empty diagnose "%TYPEIN_DIAG_CONTAINER_ID%" && docker exec -i "%TYPEIN_DIAG_CONTAINER_ID%" psql -X -U typein_e2e -d typein_mvp_e2e -v ON_ERROR_STOP=1 < "docs\migrations\mvp_disposable_full_schema.sql"
docker exec "%TYPEIN_DIAG_CONTAINER_ID%" psql -X -U typein_e2e -d typein_mvp_e2e -tA -c "SELECT version_num FROM alembic_version ORDER BY version_num"
```

Expected: `FULL_LOCAL_EMPTY_TARGET=PASS`, SQL ends COMMIT, one version row `9e72b1a430c6`.
This is the same reviewed schema; the already successful owner downgrade/re-upgrade rehearsal need not be repeated.
No test data should exist yet. Keep both the failed and new diagnostic container/data.

Reply with the exact new ID, new reviewed code SHA and explicit authorization for **one focused diagnostic** on it.
After that exact approval, the prepared non-migrating authorization tool and smallest diagnostic command are:

```bat
node e2e\local-target.cjs authorize diagnose "%TYPEIN_DIAG_CONTAINER_ID%" 9CDFED0173DA15190885C91AD8F3453C6D4E00C00A49AA78F7E80D1857481223
set "TYPEIN_E2E_PYTHON=C:\Github_folder\take-india\backend\.venv\Scripts\python.exe"
node e2e\run.cjs diagnose
```

These commands are prepared, **NOT EXECUTED**. Expected output is one actual result and `BROWSER_DIAGNOSE=... tests=1`.
Evidence goes to `work/browser-diagnose/results.json|html`, binding exact code/schema/container.
On failure inspect only structured firstFailure/cleanupFailures/serverFailures; do not request raw provider/SQL dumps.
A 1/1 pass proves only the focused setup path. A failed diagnostic requires a demonstrated fix and a new reviewed SHA
before further database execution. The nonempty target guard blocks blind repeats.

## Separate final acceptance target

After focused findings/fixes are resolved, the complete suite requires a fresh independently approved target:

| Mode | Container name / label value | Loopback port | Approval file |
| --- | --- | --- | --- |
| diagnose | `typein-mvp-e2e-diagnose` / `mvp-e2e-diagnose` | 54330 | `work/full-local-diagnose-approval.json` |
| full | `typein-mvp-e2e-full` / `mvp-e2e-full` | 54331 | `work/full-local-full-approval.json` |

Both require local Docker/PostgreSQL18, exact full ID, the dedicated `typein_mvp_e2e` database and `typein_e2e`
user, accepted schema hash, clean approved SHA, sole expected revision and zero merchants/waitlist rows initially.
Their approvals/scopes are not interchangeable. Old target port54329 is never admitted by recovery code.
The owner initializes the final target with the same guarded check-empty **full** operation and reviewed SQL,
then explicitly authorizes its exact ID/SHA before `node e2e\run.cjs full`. Do not create/run it implicitly.
Acceptance remains exactly **38/38 passed**, no skips/retries, with matching current evidence. No required scenario
was removed or relaxed. Physical UPI, real provider delivery/billing, production and five actual businesses stay separate gates.

## Database-free recovery checks

```bat
node --test e2e\reporter.test.cjs e2e\reporter-lifecycle.test.cjs e2e\target.test.cjs e2e\request-guard.test.mjs
cd backend
"C:\Github_folder\take-india\backend\.venv\Scripts\python.exe" -B -m scripts.check_database_free -k "local_error_diagnostics or onboarding"
```

The lifecycle regression uses three intentionally failing synthetic fixture cases and a passing isolation case;
its outer regression asserts that exact outcome and reports PASS. It imports no application/DB/browser fixture.
Those four fixture outcomes are not the MVP's required checks. No dependency or schema/application changes were made.

Official lifecycle/error-event contracts checked 17 December:
[Playwright reporter](https://playwright.dev/docs/api/class-reporter#reporter-on-step-end),
[TestStep](https://playwright.dev/docs/api/class-teststep),
[TestResult](https://playwright.dev/docs/api/class-testresult).
