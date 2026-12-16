# P4 unified policy and owner changes: owner review

16 December 2026, Asia/Calcutta. Feature branch `codex/v1-mvp`; the accepted
P1 branch is unchanged. This is new, unapplied SQL and is not covered by the
P1 acceptance or its historical rehearsal.

Revision `f02a8b6d4c11` follows `c82a6d91e5f0`. Upgrade preview:
`f02a8b6d4c11_unified_policy.sql`, SHA-256
`D22A54DF011AFE2A070535435870D21CE16EF72F7E59400334599AF0B17B3CCC`.
Downgrade is separately rendered as `f02a8b6d4c11_unified_policy_downgrade.sql`.
No SQL was applied by the agent.

The migration adds a nullable merchant cutoff, refund-review flag, explicit
advance-review status and hash-only additional booking management links. New
merchants default to 24 hours. Existing policies are backfilled only when all
services agree, both actions are enabled and their cutoff values match. A
merchant with no services has no legacy policy to conflict and receives 24.
All other existing merchants stay NULL and preserve their exact legacy
per-service customer permissions until an explicit owner choice. Inactive
services are included so existing customer links are not silently changed.

After a separately reviewed owner migration/deployment, Settings shows every
legacy policy for the authenticated merchant and requires an explicit choice.
No real merchant configuration was queried here; no specific live conflict is
claimed absent or resolved. A read-only owner query after application can count
the remaining choices without customer data:

```sql
SELECT count(*) AS merchants_requiring_explicit_policy_choice
FROM merchants WHERE change_cutoff_hours IS NULL;
```

Saving the merchant policy adopts one cutoff for all services. Service writes
and policy updates serialize on the merchant row, preventing stale service
creation from restoring a contradictory rule. Strictly greater than cutoff
allows customer changes; owner actions may occur after cutoff. A new owner
reschedule requires customer-agreement attestation and shares the same locked
availability/capacity validation as customer reschedules.

Customer/business cancellation flags claimed/received advances for offline
review. Claimed does not mean bank-verified receipt. Explicit Not received does
not create an obligation; rescheduling never changes the refund flag.
Notifications are consent-gated and scheduled only after commit. Additional
manage links store only hashes; existing link hashes are never rotated.

Downgrade removes only this revision's objects and refuses to run if issued
additional links, outstanding refund flags or advance-review state would be
lost. It is not routine rollback for live bookings. Do not apply the downgrade
to staging/production to test it. Migration/rehearsal remain owner-run after
review in a separately authorized disposable target.

Verification: 169 database-free tests, Ruff, dashboard lint/type/build and
storefront lint/build passed. SQL rendered offline in both directions; one
head. No actual PostgreSQL transaction/concurrency or browser flow is implied;
the full local E2E harness/explicit target authorization remains a P13 gate.
