# P5 direct UPI — local review, 16 December 2026

Feature branch: `codex/v1-mvp`, separate from the unchanged accepted P1 candidate.
Unapplied revision `03c7d9e21a60` follows unapplied P4 `f02a8b6d4c11`.
Upgrade preview: `03c7d9e21a60_direct_upi.sql`, SHA-256
`4D30ACAAB53C076183A212901BFE796E8094DB505D831E9283139FB5ABC85FC7`.
Downgrade preview: `03c7d9e21a60_direct_upi_downgrade.sql`.

The revision adds merchant payee settings, booking-snapshotted instructions,
claim/receipt timestamps, an optional customer-supplied reference and offline
refund-review outcome. It does not alter existing tables' ownership, recreate
tables, change prior revisions or collect/process money. The downgrade refuses
to remove booking instruction/payment-review history. No migration was applied.

Positive advances reserve an unpaid hold for thirty minutes. Lazy expiry removes
it from availability; an expired hold cannot be claimed or restored by receipt.
The owner accepted late receipt on 16 December: it remains EXPIRED/CANCELLED,
is flagged for offline refund review and sends no automatic confirmation.
An unexpired claim confirms once as CLAIMED, never as bank-verified receipt.
Authenticated owners attest receipt (including cash), or cancel as Not received
without creating a refund obligation. Cancellation of CLAIMED/RECEIVED bookings
flags offline review. Rescheduling preserves existing refund state. An offline
resolution requires owner attestation; recorded receipts cannot be dismissed as
unreceived. Closed claims can be verified without reopening capacity.

One unpaid active hold per normalized merchant/customer is serialized through
the existing customer upsert lock. Claimed, cancelled and expired holds are not
counted. Existing rolling three-success cap still counts successful cancelled
bookings, including a claimed booking later marked Not received. Public creation
attempts use the existing bounded per-process IP limiter: ten/sixty seconds,
429 plus Retry-After. Availability/manage reads do not use that limiter. Multiple
API workers would each have a budget; no shared limiter provider was introduced.

QR encoding requires the narrowly scoped `qrcode==8.3` Python dependency. PNG
rendering uses the standard library, no image/storage/QR service or frontend
dependency. Merchant QR download reuses it. The pinned package's public metadata
was checked 16 December. This is the only new application dependency in P5.

Required remaining evidence: owner review and isolated owner-run rehearsal of
new P4/P5 SQL; explicit disposable DB authorization for race/E2E tests; GPay,
PhonePe and Paytm on real phones, including prefill rejection/copy fallback;
later authorized provider delivery. Late unclaimed receipt never automatically
restores a booking; new bookings must pass normal availability checks. A code
check or QR image is not proof of an actual payment or provider delivery.
