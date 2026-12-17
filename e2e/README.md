# Local browser verification

Recovery after the failed `3c59a26` full run: see `../docs/full-local-recovery.md`.
The original failed container and reports are preserved. `diagnose` requires its own approved empty
PostgreSQL18 target on loopback54330; final `full` uses a different approved empty target on54331.
Neither mode accepts the preserved old54329 target or its approval. Do not run a DB mode until exact approval.

Run from Windows CMD in the feature checkout:

```bat
node e2e\install.cjs
node e2e\prepare.cjs
node e2e\run.cjs mocked
```

The isolated test-only `@playwright/test==1.66.0` dependency is necessary because
neither frontend supplied a browser runner. Official Playwright configuration
and public npm package metadata were checked on 16 December 2026. The installer
uses empty task-local npm configuration files, no inherited provider credentials
and no install scripts. Existing application dependency directories are untouched.
Chrome must be installed. Desktop Chrome and Pixel 7 emulation use separate,
ephemeral browser contexts; emulation is not physical-phone UPI evidence.

Preparation checks/builds both frontends against the fixed synthetic loopback
API origin. It disables Vite environment-file loading, blocks Node reads/opens
of `.env*` and passes only whitelisted OS variables to children. The runner owns
three fixed loopback ports (3300/3517/3999), refuses an existing server and stops
its processes when tests finish. It never imports backend fixtures or opens a
database. The mock server has synthetic in-memory data and no provider client.
Browser pages abort external navigation/requests. This mode intentionally
does not prove SQL transactions, signature handlers or real provider delivery.

Results: `work/browser-mocked/results.json` and `results.html`. No request dumps,
cookies, authorization headers, raw manage links, traces or videos are saved.
Failure reporting retains test name/status/action line while redacting long
token-like strings and manage paths. Failures are not retried or skipped.

Full browser/API/PostgreSQL mode is prepared in `full/` and `full-server.py`.
It is not executed by the commands above. See `../docs/mvp-owner-release.md` for
the exact owner review/rehearsal/initialization and target authorization steps.
Then `node e2e\run.cjs full` admits only that clean reviewed commit, schema and
dedicated loopback PostgreSQL18 container. All application APIs and PostgreSQL
are real; only external providers/clock are doubled. One specific historical
policy fixture is isolated in the runner, never the production API/container.
There are 38 prepared desktop/mobile checks; a refused or syntax-only run is not
a full PASS. Results bind the approved commit/schema/container and go to
`work/browser-full/results.json|html`. No provider delivery/payment is implied.
Never target shared/staging/production with this DB-backed suite. Agents do not
apply migrations even on this disposable target. A fresh empty target is needed
for each full run; synthetic data is retained for failure review and owner cleanup.
