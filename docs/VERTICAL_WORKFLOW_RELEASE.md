# Typein workflow release

The staging pilot release at `2255c7d` used schema `10ac00000002`. This candidate expects `10ac00000005`.

## What to verify

| Journey | Acceptance checks |
| --- | --- |
| Salon and standard bridal appointments | Configure business split hours and professional availability. Combine up to four appointments with one eligible professional. Check the displayed price, advance and duration. Reschedule without repricing. |
| Nails and lashes | Select a variant and up to three add-ons. Check that removal time is included. Prevent two choices from the same exclusive group. Confirm itemized details survive a service edit. Use the business contact route for privately shared reference photos. |
| Yoga and dance | Create a paid class and allow a limited number of free trial seats. Mix paid and trial bookings within the same capacity. Repeat with the last seat under concurrency. Mark attendance from the roster. |
| Existing customers and businesses | Verify one-service bookings, separate free demos, closed days, schedule exceptions, session renewal, 14-day trial on setup completion and both owner/customer change paths. |
| Messaging and payments | Verify optional consent, existing confirmation and change notifications, no confirmation before receipt verification, owner fallback, trial reminders, and the independent Razorpay subscription lifecycle. Live evidence uses the existing release sheet. |

Attendance uses existing owner access. Current UPI advances and the business-wide cancellation policy apply to the whole appointment. A service can opt in to combinations. A secondary service with its own options or intake uses its own booking.

## Schema cutover

- [Staging upgrade from 10ac00000002](migrations/pilot_staging_upgrade.sql).
- [Upgrade from 9e72b1a430c6](migrations/pilot_upgrade.sql) for an environment independently verified at that revision.
- [Offline downgrade preview](migrations/pilot_downgrade.sql). Existing feature data blocks downgrade. Retain a fresh recovery point and coordinate a forward fix when data must be preserved.
- Use the [approved release checklist](PHASE4_LIVE_VERIFICATION.md) for environment checks, backup, readiness and external verification. Substitute the approved candidate SHA, branch and schema for historical examples. The owner applies only the reviewed SQL for the confirmed target and revision. Check a healthy API before updating the two frontend aliases.
- For staging signup verification, open the staging storefront and follow the signup button to the staging dashboard. Use separate browser sessions and controlled accounts for isolation checks.

## Remaining decisions and live evidence

- Reference images require approved private storage and an agreed retention policy. Publish the existing business WhatsApp contact path while that decision is open.
- Record provider deliveries and the real billing lifecycle separately from mocked results. Run the physical UPI and WhatsApp/Instagram in-app browser checks, then record production readiness and the five-business pilot.
