# Release 3 checklist

Source: `docs/RELEASE_3_PROMPT.md`. Branch `claude/release-3`, started from `4793866`.
A line is ticked only when its named test passed.

## Section 1. Set-up
- [x] 1.1 Worktree `typein-release-3`, branch `claude/release-3` from `4793866`
- [x] 1.2 Prompt saved as `docs/RELEASE_3_PROMPT.md`; `CLAUDE.md` saved
- [x] 1.3 This checklist
- [x] 1.5 One additive migration `10ac00000009`; upgrade and downgrade rehearsed: `e2e/release-3-schema-rehearsal.cjs`
- [x] 1.6 Staging and production SQL files with guards, both guards tested locally: `e2e/release-3-schema-rehearsal.cjs`

## Section 2. Fixes
- [x] 2.1 Service edits change only the fields that were sent: `test_partial_service_save_changes_only_the_sent_field`
- [x] 2.2 Two Subscribe requests return one subscription: `test_two_subscribe_requests_return_the_same_subscription`
- [x] 2.3 Deleting a business cancels its Razorpay subscription first: `test_deleting_a_business_cancels_its_subscription`, `test_business_stays_when_its_subscription_cannot_be_cancelled`
- [x] 2.4 Plan payment saves the amount the owner entered: `test_plan_payment_saves_the_amount_the_owner_entered`
- [x] 2.5 Ending a plan with a payment waiting is refused: `test_plan_with_a_payment_waiting_cannot_be_ended`, `test_payment_reported_after_the_plan_ended_is_recorded_only`
- [x] 2.6 "Entered by mistake" never re-opens an ended or declined plan: `test_entered_by_mistake_keeps_an_ended_plan_ended`, `test_entered_by_mistake_keeps_a_declined_plan_declined`
- [x] 2.7 A declined plan request can still report an open payment: `test_declined_request_can_still_report_an_open_payment`
- [x] 2.8 Quick add, Add another starts empty: `Release 3 Add another starts an empty booking and keeps only the day`
- [x] 2.9 Removing staff with future bookings is refused with number and link: `test_staff_with_future_bookings_cannot_be_removed`, `Release 3 staff with future bookings stay and the owner sees which bookings`
- [x] 2.10 Class change asks for a new preview when seats or bookings changed: `test_class_change_asks_for_a_new_preview_when_seats_changed`
- [x] 2.11 A public booking cannot turn offers on again: `test_public_request_cannot_turn_offers_on_again`
- [x] 2.12 Plan booking has a request id: `test_repeated_plan_booking_creates_one_booking`
- [x] 2.13 Short server errors never close the dashboard or a form: `Release 3 a short 500/503 server error keeps the dashboard and the open form`, `Release 3 a server error keeps an open booking and its form`
- [x] 2.14 Database tests run only against a local disposable database: `test_database_tests_refuse_every_other_database`
- [x] 2.15 `deploy-vercel.ps1` refuses to run: `deploy-vercel.ps1 refuses and points to the release steps`
- [x] 2.16 Job errors reach Sentry; failed alerts fail the run: `test_job_problems_reach_error_reporting_without_private_data`, `test_run_with_failed_alerts_is_not_successful`, `test_unexpected_alert_error_is_counted_as_an_error`
- [x] 2.17 Failed trial reminders are tried again, never sent twice: `test_failed_trial_reminder_is_retried_when_the_job_runs_late`, `test_trial_reminder_is_never_retried_after_the_duplicate_protection_ends`
- [x] 2.18 Login limits per account that survive a deploy: `test_account_limit_is_saved_and_the_wait_stays_short`, `test_a_stranger_cannot_lock_out_a_browser_the_owner_uses`
- [x] 2.19 Password reset ends every session: `test_password_reset_ends_a_session_started_at_the_same_moment`
- [x] 2.20 Push safety reported (read only): [RELEASE_3_PUSH_SAFETY.md](RELEASE_3_PUSH_SAFETY.md); the founder checks the Railway switch

## Section 3. Demo stores
- [x] 3.0 `/demo` page with nine cards, Start free trial and the marketing tag: e2e/full/demo-stores.spec.mjs "the demo page lists all nine stores"
- [x] 3.1 `is_demo_store`; names starting with `demo` reserved: backend/tests/test_release3_demo_stores.py test_nobody_can_register_or_reset_a_demo_store, test_database_refuses_payment_details_on_a_demo_store
- [x] 3.2 Demo bar on every demo page; not indexed: e2e/full/demo-stores.spec.mjs checkPage on every page
- [x] 3.3 Never locks; left out of alerts, reports, reminders, emails and counts: backend/tests/test_release3_demo_stores.py test_stores_never_lock_and_stay_out_of_everything
- [x] 3.4 No UPI ID, QR code or UPI button: backend/tests/test_release3_demo_stores.py test_advance_shows_both_states_and_is_accepted_by_itself; e2e/full/demo-stores.spec.mjs payInDemo
- [x] 3.5 Demo Customer and reserved number, visitor limit: backend/tests/test_release3_demo_stores.py test_one_number_never_blocks_visitors_but_an_address_is_limited, test_demo_number_is_refused_in_a_real_store
- [x] 3.6 Two labelled previews; claimed payment accepted by itself: backend/tests/test_release3_demo_stores.py test_plan_payment_is_accepted_by_itself, test_real_claim_is_never_accepted_by_itself; e2e/full/demo-stores.spec.mjs previews
- [x] 3.7 Daily step: old bookings removed, workshops 7 to 21 days ahead: backend/tests/test_release3_demo_stores.py test_daily_step_keeps_new_visits_and_never_touches_a_real_business, test_daily_step_removes_old_plans
- [x] 3.8 Invented names, safe content, image sources in `docs/DEMO_IMAGES.md`: docs/DEMO_IMAGES.md; pictures and texts read by eye
- [x] 3.9 One repeatable command that refuses other businesses: backend/tests/test_release3_demo_stores.py test_command_creates_nine_stores_and_can_run_again, test_command_refuses_a_real_business_before_any_change
- [x] 3.10 Nine stores tested at 390 px and 1280 px: e2e/full/demo-stores.spec.mjs nine stores at 390 px and 1280 px

## Section 4. Help button
- [x] 4.1 Top bar on phone, side menu on desktop: e2e/mocked/release-3-owner.spec.mjs "Help in the app sits in the frame"
- [x] 4.2 Sign-in, sign-up, set-up steps, Billing, locked page, error page: e2e/mocked/release-3-owner.spec.mjs "Help on signed-out pages", "Help is on every setup step", "Help is on the locked page and the error page"
- [x] 4.3 Message text without customer data: e2e/mocked/release-3-owner.spec.mjs exact text, no ids
- [x] 4.4 44 px, screen reader label, not on stores: e2e/mocked/release-3-owner.spec.mjs helpText checks size and label; the button is only in the owner app

## Section 5. Subscription safety
- [x] 5.1 Manual access with record and command: backend/tests/test_release3_access_and_clients.py four test_manual_access tests
- [x] 5.2 Billing page message when checkout cannot open: e2e/mocked/release-3-owner.spec.mjs "Billing never shows a technical error"
- [x] 5.3 Read-only Razorpay check and the failed test debit explained: backend/unit_tests/test_razorpay_diagnostic.py; docs/RAZORPAY_STATUS.md
- [ ] 5.4 Razorpay test account journey on staging. Setup check on 30 December: test key, secrets, plan at Rs 1,999 and Subscriptions all "yes". On 1 January a business whose trial had ended paid Rs 1,999: captured at once, webhooks applied, Billing Active. A business still on trial was authorised with Rs 5, refunded. Fault found and fixed: Billing showed "We could not check your payment yet" although the payment was good; tests `Paying during the trial shows the real result` and `Paying after the trial shows the real result`. Open: the first charge that Razorpay starts by itself when a trial ends, 2 January (ticket 22448753)

## Section 6. Small improvements
- [x] 6.1 Pricing page and header: Start free trial: e2e/full/helpers.mjs verifyTrialLinks, used in mocked and acceptance
- [x] 6.2 Staff hours for every business with staff: e2e/mocked/release-3-owner.spec.mjs "More has Staff hours"
- [x] 6.3 Clients: Add client: backend/tests/test_release3_access_and_clients.py three test_add_client tests; e2e/mocked/release-3-owner.spec.mjs
- [x] 6.4 Client page: Give a plan: e2e/mocked/release-3-owner.spec.mjs "Give a plan opens on the client page"
- [x] 6.5 Payment names UPI, Cash, Card, Other: e2e/mocked/release-3-owner.spec.mjs "payment names are UPI, Cash, Card and Other"
- [x] 6.6 Old documents updated or marked: README.md and e2e/README.md rewritten, ten files marked
- [x] 6.7 Plans page: all plans, search: backend/tests/test_release3_access_and_clients.py test_plans_load_in_parts_and_can_be_searched; e2e/mocked/release-3-owner.spec.mjs

## Affiliate tracking (docs/AFFILIATE_TRACKING_PROMPT.md)
- [x] A2.1 Code read only on marketing pages, /demo, demo stores and sign-up: e2e/mocked/release-3-partner.spec.mjs "a real store, booking page, private link and the owner app never read a code"
- [x] A2.2 Only 1 to 64 letters, digits, - and _: e2e/mocked/release-3-partner.spec.mjs "wrong codes are ignored"; backend/tests/test_release3_affiliate.py test_wrong_or_expired_codes
- [x] A2.3 Cookie for 60 days, first creator, one setting: e2e/mocked/release-3-partner.spec.mjs "the first creator keeps the credit"; scripts/partner_links.test.cjs
- [x] A2.4 Works with cookies blocked, code passed in the link: e2e/mocked/release-3-partner.spec.mjs "with cookies blocked"
- [x] A2.5 No ReferralRocket script: e2e/mocked/release-3-partner.spec.mjs "no page loads a ReferralRocket script"
- [x] A2.6 Code removed from the address before the marketing tag: scripts/partner_links.test.cjs; order read in a real build
- [x] A3.1 Code and date saved at sign-up, never changed: backend/tests/test_release3_affiliate.py test_sign_up_saves_the_code_and_its_date
- [x] A3.2 Existing accounts get no code: only sign-up reads a code; same test
- [x] A3.3 Demo stores never get a code or count: backend/tests/test_release3_affiliate.py test_a_demo_store_can_never_hold_a_code
- [x] A3.4 Own sign-up is marked, not blocked: backend/tests/test_release3_affiliate.py test_own_sign_up_is_marked_and_not_blocked; by email only, ReferralRocket gives no phone
- [x] A4.0 ReferralRocket documentation read, sign-in method found or asked: docs/AFFILIATE_TRACKING.md, header x-api-key; 10 questions for their support
- [x] A4.1 addParticipant after the email is confirmed: backend/tests/test_release3_affiliate.py test_one_sign_up_call_after_the_email_is_confirmed
- [x] A4.2 qualifyParticipant only after a real captured payment: backend/tests/test_release3_affiliate.py test_only_a_captured_payment_makes_one_sale
- [x] A4.3 AFFILIATE_COMMISSION_MODE, first payment by default: backend/tests/test_release3_affiliate.py test_every_payment_mode_reports_each_month_once
- [x] A4.4 Refund or reversal: no call exists, so the founder gets an email: backend/tests/test_release3_affiliate.py test_the_founder_gets_one_email
- [x] A4.5 Only email, code and amount are sent: backend/tests/test_release3_affiliate.py exact bodies; test_a_business_without_a_code_is_never_sent
- [x] A4.6 Queue in the same transaction, unique key, retry: backend/tests/test_release3_affiliate.py down, lost answer and refused tests
- [x] A4.7 No second Razorpay webhook: the existing webhook queues the sale
- [x] A4.8 Settings, off by default, key never printed: backend/tests/test_release3_affiliate.py test_nothing_is_saved_or_sent_while_tracking_is_off, test_logs_hold_no_code_email_or_key
- [x] A5 Privacy page and the line on sign-up: e2e/mocked/release-3-partner.spec.mjs
- [x] A6 Command and SQL query with the founder's numbers: backend/tests/test_release3_affiliate.py test_numbers_are_read_only
- [x] A6b Commission: Rs 1,000 for each of the first 6 captured payments of a business, by creator and month; refunds do not count: `backend/app/jobs/affiliate_commission.sql`, backend/tests/test_release3_affiliate.py test_commission_is_1000_for_each_of_the_first_six_payments, test_a_new_subscription_continues_the_count, test_refunded_and_failed_payments_do_not_count, test_commission_is_split_by_creator_and_indian_month, test_a_refund_of_any_month_is_saved_and_lowers_the_commission
- [x] T1 Free trial 7 days; started trials and reminders unchanged; `BILLING_TRIAL_DAYS` changes only with the new code: backend/unit_tests/test_onboarding.py test_new_trial_is_seven_days_and_a_started_trial_keeps_its_end, backend/unit_tests/test_production_safety.py test_production_trial_policy_accepts_seven_days_and_rejects_old_override, backend/unit_tests/test_trial_reminders.py, e2e/mocked/flows.spec.mjs, docs/RELEASE_3_PRODUCTION_PLAN.md
- [x] A7 Tests 1 to 7, with a fake ReferralRocket server only (no test campaign exists): e2e/mocked/release-3-partner.spec.mjs and backend/tests/test_release3_affiliate.py, all passed on `f962ad4`
- [x] W1 Way back for production: `docs/migrations/release_3_production_rollback.sql` and `docs/RELEASE_3_PRODUCTION_PLAN.md`. Run on disposable PostgreSQL on 30 December: the schema equals a fresh `10ac00000008`, old rows unchanged; refused with every kind of Release 3 data, on staging, on the wrong schema and on a busy table, each time without a change
- [x] A8 Report: given to the founder on 30 December

## Section 7. Owner alerts
- [x] 7.1 Newer templates on staging, five alerts, email fallback, way back. New booking, changed, cancelled, two payment checks and a free trial were accepted by Meta on 30 December within 3 seconds; plan request and plan payment went by email. Payment reminders, the morning message and the two emails arrived on 31 December; the founder sent pictures of them

## Section 8. Checks
- [x] 8.1 All existing checks on one clean commit: `be6cbdb` (31 December; after it only documents and the Billing message fix of 1 January changed); lint and types clean, 117 gates, 513 unit, 42 waitlist, 513 database-free, 56 Node, 302 PostgreSQL, 146 mocked, 14 acceptance and 188 full browser (19 skipped on purpose on the second screen size), three schema rehearsals
- [x] 8.2 New tests for every change: named at each point above
- [x] 8.3 Nine business journeys: `e2e/full/release-3-journeys.spec.mjs`, on both screen sizes
- [x] 8.4 Screens at 360, 390 and 1280 px with long names and open keyboard: 22 screens looked at; found the store buttons on two rows at 360 px, fixed: `the store buttons stay on one row on a small phone`
- [x] 8.5 Whole diff read again by two fresh reviewers: 12 faults found, all fixed; tests named in commit `adf8e59`
- [x] 8.6 Staging release and journeys. Tested on 30 and 31 December with the founder signed in: bookings, advance payment with Received, free trial, plan request with Not received, Help, Billing, and one phone-size booking in each of the nine demo stores with no message sent. Two faults found, fixed and tested: a free visit said "Pay at your visit"; Today did not show the day of a payment to check. The human check was replaced by Cloudflare's test answer only during the tests; afterwards three bookings without a valid check were refused. Not received on a booking passed on 31 December

## Notes
