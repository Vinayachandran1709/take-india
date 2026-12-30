# Release 3 checklist

Source: `docs/RELEASE_3_PROMPT.md`. Branch `claude/release-3`, started from `4793866`.
A line is ticked only when its named test passed.

## Section 1. Set-up
- [x] 1.1 Worktree `typein-release-3`, branch `claude/release-3` from `4793866`
- [x] 1.2 Prompt saved as `docs/RELEASE_3_PROMPT.md`; `CLAUDE.md` saved
- [x] 1.3 This checklist
- [ ] 1.5 One additive migration `10ac00000009`; upgrade and downgrade rehearsed
- [ ] 1.6 Staging and production SQL files with guards, both guards tested locally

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
- [ ] 4.1 Top bar on phone, side menu on desktop
- [ ] 4.2 Sign-in, sign-up, set-up steps, Billing, locked page, error page
- [ ] 4.3 Message text without customer data
- [ ] 4.4 44 px, screen reader label, not on stores

## Section 5. Subscription safety
- [ ] 5.1 Manual access with record and command
- [ ] 5.2 Billing page message when checkout cannot open
- [ ] 5.3 Read-only Razorpay check and the failed test debit explained
- [ ] 5.4 Razorpay test account journey on staging

## Section 6. Small improvements
- [ ] 6.1 Pricing page and header: Start free trial
- [ ] 6.2 Staff hours for every business with staff
- [ ] 6.3 Clients: Add client
- [ ] 6.4 Client page: Give a plan
- [ ] 6.5 Payment names UPI, Cash, Card, Other
- [ ] 6.6 Old documents updated or marked
- [ ] 6.7 Plans page: all plans, search

## Section 7. Owner alerts
- [ ] 7.1 Newer templates on staging, five alerts, email fallback, way back

## Section 8. Checks
- [ ] 8.1 All existing checks on one clean commit
- [ ] 8.2 New tests for every change
- [ ] 8.3 Nine business journeys
- [ ] 8.4 Screens at 360, 390 and 1280 px
- [ ] 8.5 Whole diff read again
- [ ] 8.6 Staging release and journeys

## Notes
