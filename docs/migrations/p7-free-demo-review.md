# P7 free demo — local review, 16 December 2026

Unapplied revision `7a41f0d62b33` follows `03c7d9e21a60`. Upgrade preview
`7a41f0d62b33_free_demo.sql`, SHA-256
`843DF28CFC938A3FA836496490434C49B8E827EE1BBE795645D6A5A5074533CF`.
The companion downgrade preview refuses removal if any demo booking exists,
so eligibility history cannot silently disappear. Existing services/bookings
default false; none is retroactively classified as a demo.

The server forces demo prices/advances to zero. A booking snapshots the demo tag;
changing a service later cannot reset a customer's eligibility. Eligibility uses
the existing normalized phone/customer within the merchant, not the submitted
name. The existing customer upsert lock serializes attempts; a partial unique
index also rejects multiple non-cancelled demos for that merchant/customer.
Cancellation releases eligibility, while completed/no-show bookings retain it.
The ordinary rolling booking cap continues to apply independently.

Local mocked/offline checks and visible service/booking tags are prepared;
actual PostgreSQL races and browser flows still need the explicitly authorized,
owner-initialized disposable target. No migration applied or provider action.
This preview is separate from the unchanged accepted P1 SQL and needs owner review.
