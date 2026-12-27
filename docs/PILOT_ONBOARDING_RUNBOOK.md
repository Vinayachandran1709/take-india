# typein • assisted pilot onboarding

Allow ten minutes for setup. Leave extra time for real-device checks. The owner enters their own password and checks their own bank account. Never record credentials, customer names, private links, payment references or passwords in the tracker. Keep public signup closed to promotion until sign-off.

## 10 minutes with the owner

| Minute | Ask the owner to do this | Verify together |
| --- | --- | --- |
| 0–1 | Choose an owner-controlled inbox. Sign up or resume their saved setup. | Use the correct site and business. Stop if another account’s data appears. |
| 1–2 | Save business name, vertical, owner name, phone, city and public slug. | Confirm spelling. Finalize the URL before sharing or creating a booking. Old QR codes and URLs stop working after a change. Any booking locks the slug. |
| 2–4 | Name the first service. Choose Class or Appointment. Set the price, advance, whether the owner provides services and opening hours. | Confirm who actually delivers the service. Select Yes only when the owner works on bookings. For an advance enter UPI ID and payee name privately. Confirm both in the owner’s payment app before customers pay. |
| 4–5 | For classes choose days, teacher, start, end and seats. For appointments choose duration. Edit any closed days, early opening or late closing. | New default is 10 am–8 pm all week. Check Sunday explicitly. Existing businesses keep their hours. |
| 5–6 | Agree the cancellation and rescheduling cutoff. Finish setup and open Billing. | A new account gets 14 days from completion. Record the displayed expiry privately. An existing expiry stays unchanged. No paid checkout is needed for onboarding. |
| 6–7 | Open Services and Schedules. Confirm the staff assignment for every service, prices and intake questions. | Verify an occupied person cannot be booked twice. Set a new class date for a holiday or substitute a teacher using preview. A time change or insufficient seats requires confirmed cancellations and rebooking. |
| 7–8 | Open Settings. Add address, area, Maps share URL and optional separate alert phone. Expand Optional logo and cover only if approved public image URLs are available. | Preview the customer view. Check location and Call or WhatsApp destination, hours, advance, owner alerts and cutoff. Confirm any retention policy is visible before agreement. No file hosting is required. |
| 8–9 | In Settings download the QR PNG. Scan it on another phone. Have a consenting participant choose a service, date, available time, name, phone and optional note. | Use one submission for one class seat. Contact the business for groups. Leave WhatsApp unchecked unless the person opts in. Use an agreed pilot transaction only. Check amount and timezone. |
| 9–10 | Find the booking on Agenda or Bookings with the right date filter. Show the owner how to check the customer record, cancel, reschedule and correct attendance. | Confirm received versus unverified amounts, the customer status and delivery evidence separately. Mark the pilot pending until the owner has used the flow independently. |

### Two examples

- **Yoga or dance.** Sunday 6–7 am, 12 places, ₹350, no advance. Select a teacher. Confirm Sunday is open, one booking uses one place, and the last place cannot be oversold. A free demo allows one non-cancelled demo per phone and business. Changing attendance does not grant another demo.
- **Salon or nail studio.** Cut and style, 60 minutes, ₹950 with ₹200 direct UPI advance. For a solo owner select Yes. Set closing time to 10 pm to offer 9 pm. Verify one service cannot overlap another for the same stylist. Name and price edits must leave older booking records unchanged.

### Show the owner what happens after a payment claim

1. Public holds last 15 minutes. A manual pending payment lasts 30 minutes. Use the booking’s explicit private copy/share action for recovery. Never share a private customer link in a group. Earlier valid links continue to work.
2. After “I’ve paid”, the booking stays under review and occupies capacity. Check the UTR against the **receiving account**. A screenshot alone is insufficient. Resolve each alert promptly. Only one open claim is allowed per phone per business.
3. Received confirms the booking. Check confirmation only when the customer opted in. Record the remaining balance offline when actually collected. If money did not arrive, use **Not received - cancel** and recheck availability.
4. Route a late payment to refund review without restoring the slot. Business cancellations remain in review. Only retain a received advance for a customer cancellation when the policy was disclosed and accepted. Note the outcome and any offline refund. typein does not move this money.
5. Mark attendance after the start. Correct mistakes with confirmation within 24 hours of first marking. Check attended and no-show counts in Customers and the exported CSV. Handle exported customer data privately.

## Five businesses • live tracker

These niches are recruitment suggestions. The local examples do not count. Fill in the city only with permission. Keep notes anonymous and store any evidence separately.

| ID | Suggested niche | City | Status | Findings / issue IDs | Highest severity | Blocker? | Owner acceptance / date | Launch sign-off |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| P01 | Yoga | — | Awaiting pilot | — | — | Unknown | — | Pending |
| P02 | Dance | — | Awaiting pilot | — | — | Unknown | — | Pending |
| P03 | Salon | — | Awaiting pilot | — | — | Unknown | — | Pending |
| P04 | Nail studio | — | Awaiting pilot | — | — | Unknown | — | Pending |
| P05 | Bridal studio | — | Awaiting pilot | — | — | Unknown | — | Pending |

**Exit for each business.** The owner can independently publish the intended service, accept and find a real booking, handle changes, reconcile applicable advances and reach a customer. Record what was actually exercised and why any scenario was inapplicable. Fix critical issues, retest with the affected owner and obtain explicit sign-off. The owner makes the final launch decision after all five and the [live gates](PHASE4_LIVE_VERIFICATION.md).

| Issue | Pilot | Workflow and expected vs observed | Severity | Launch blocker | Responsible person | Status / retest evidence |
| --- | --- | --- | --- | --- | --- | --- |
| — | — | — | — | — | — | — |

**Triage.** Stop for P0 data exposure, wrong charge or double booking. Hold launch for P1 broken signup, booking, delivery, cancellation or payment review. Track P2 usability issues separately. Every P0/P1 needs a named owner, fix, verification and closed decision.

## Incident and rollback card

- **Contain.** Pause outreach and new intake. Hiding signup buttons alone leaves the API open. No global kill switch is assumed. The operator should use an existing approved ingress maintenance rule for POST `/api/v1/auth/signup`, `/api/v1/bookings/initiate` and, if essential, `/api/v1/bookings/manual`. Preserve callbacks, status reads and recovery access. If selective controls are unavailable, escalate for a controlled maintenance window. Do not improvise DNS changes or delete bookings.
- **Reconcile.** Record the affected build, IST window and counts. Check Railway sanitized failure categories, Sentry, Meta delivery statuses, Resend events and Razorpay webhook deliveries. Reconcile each charge before any retry. Check the Bookings → Needs verification filter and Unverified UPI badge for `PAYMENT_UNDER_REVIEW` and the refund queue for `refund_due`. Contact the affected owner privately. Never use a payment claim to infer a successful debit.
- **Recover.** Freeze writes. Keep the fresh pre-change recovery point and preserve new records. If failure predates any incompatible write, the owner can review `docs/migrations/pilot_downgrade.sql` and, only with explicit approval on the privately confirmed environment from the release sheet, run `"%PILOT_PY%" -m alembic downgrade 9e72b1a430c6` from backend. Require exactly that head. If a guard refuses or new data exists, stop. Never force removal. Prefer a forward repair or isolated recovery branch with reconciliation. Do not route customers to a stale snapshot.
- **Restore service.** Pair the compatible API and dashboard/storefront releases. Verify health and schema, billing/webhook processing, login and booking reads. Reconcile missed deliveries before lifting maintenance. Record outcome, affected owners and incident closure. No automatic rollback is configured here.

## Internal rehearsal

Use a clean CMD in the pilot worktree with Docker Desktop running and the approved local Python interpreter. This command accepts no database or target arguments. The launcher requires the signed local policy, a clean Git revision and a new empty disposable PostgreSQL 18 container. It refuses inherited provider/database settings. The sample accounts use temporary credentials that are never displayed. Use this for workflow verification only.

```bat
set "TYPEIN_E2E_PYTHON=C:\Github_folder\take-india\backend\.venv\Scripts\python.exe"
node e2e\verified-local.cjs seed
```

## Stage 2 setup and handoff

After the four sign-up screens, open **Today → Finish setting up**. Check the business type, details, services, hours, payment choice, three common questions, and how existing clients will be brought in. Then make a test booking, copy the public link, confirm the business's WhatsApp alerts and install typein on the owner's phone. Read the displayed reference before cancelling a test booking.

For a service business, begin with one service and realistic time slots. For a class business, add one recurring class and a plan, then try a small import. For a clinic, keep sensitive notes out of typein. Use the [founder guide](stage-2-founder-guide.md) to practise a working day with the owner.
