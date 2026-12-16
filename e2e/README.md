# Local browser verification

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

Full browser/API/PostgreSQL mode is a separate remaining task. The current runner
refuses it; do not relabel these mocks as full-stack E2E. It needs the complete
real API/provider-double harness plus an explicitly authorized dedicated loopback
database identity and owner-applied reviewed schema. No migration application or
shared/staging/production fixture operations are authorized by these commands.
