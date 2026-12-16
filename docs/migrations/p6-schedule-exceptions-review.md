# P6 one-off scheduling — local review, 16 December 2026

Unapplied revision `d6f8a2c071bb` follows `7a41f0d62b33`. Upgrade/downgrade
previews are the corresponding `d6f8a2c071bb_schedule_exceptions*.sql` files.
Upgrade SHA-256: `0551BCDD0E2FAC63CD2F7632AFAFD5338F2D39EE0A706B886AD78FAA0113654E`.
No database was contacted or migration applied. P1 acceptance does not cover
this new SQL. See the canonical tracker/audit for current evidence and gates.

The revision adds a tenant-scoped exception table, nullable class teacher and
dated-session metadata. Extra sessions get separate dated class identities, so
their capacity does not consume a weekly occurrence's seats. The existing
weekly identity constraint is replaced by an equivalent partial unique index
for weekly rows, plus a separate active dated-session unique index. This is a
constraint replacement, not a table/data recreation; review its lock requirements
with the owner before applying. No customer/bookings table is dropped. The
downgrade refuses if any exception, dated-session or teacher history exists.

All five types reach shared booking/availability/rescheduling checks:
CANCEL_SESSION, CHANGE_SESSION, EXTRA_SESSION, BLOCK_DAY and STAFF_OFF. Weekly
templates remain unchanged by exceptions. Time/capacity/teacher changes cancel
affected future bookings only after a reviewed preview and explicit confirmation;
customers rebook normally. Same-resource overlapping exceptions reject with an
explanation; independent resources and adjacent half-open time windows can coexist.
Teacher checks also protect appointment/class conflicts before seats are booked.

Preview fingerprints include the normalized action, relevant schedule and affected
booking state. Confirmation takes the merchant lock before booking locks, recomputes
the preview, rejects stale data and records idempotent action identifiers. Creation,
manage/owner changes and schedule/staff writes use the same tenant lock order.
Removal/editing also previews any affected dated/changed-session bookings; previous
cancellations are never restored. Received/claimed advances receive offline refund
review flags under the accepted policy. Existing consent-gated business-cancellation
notifications run only after commit, with failures isolated from the saved action.

Local evidence: database-free route/service tests, offline SQL, frontend checks,
and explicitly mocked desktop/mobile Chrome preview/attestation flows. These do
not prove actual PostgreSQL locking/races or real WhatsApp delivery. New SQL still
requires owner review/application, disposable DB authorization and full local E2E.
