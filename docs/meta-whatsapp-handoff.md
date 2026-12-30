> **Old, do not use.** This file is history. Use [CLAUDE.md](../CLAUDE.md) and [README.md](../README.md). Do not change anything in Meta.

# typein WhatsApp handoff (6 December 2026)

This document records the permitted Meta account audit and the original **v1-booking branch** code. The later local staging integration and revised migration parent are documented in [whatsapp-integration-local.md](whatsapp-integration-local.md). No migration was applied, no service was deployed, and no message was sent.

## Meta account audit

- Business: R Vinayachandran `1661466505725654`; Meta reports business verification complete and business profile complete.
- Sender `+91 88255 05430` is registered and linked; its name is Typein. The account listing associates the allowed Messaging Account with the Typein WhatsApp Account named in the task, but both the direct sender lookup and the account-scoped number lookup return a different Typein WhatsApp Account record for this sender. The allowed Messaging Account can list the sender. Resolve this identifier discrepancy in Meta before a live send. The tools did not expose display-name review state, quality rating, messaging tier, platform type, or complete business profile fields.
- Allowed Messaging Account: typein `3127769814093517`, approved. The other Messaging Account, R Vinayachandran `1161443653258235`, was read only.
- App: typein `1980113123367401`. No webhook callback is configured; zero fields are subscribed. This account is subscribed to the app. The app is in development mode.
- Meta reports a payment method on the allowed account. Billing currency was not exposed by the connector.
- The connector has no business-profile read or update tool. The requested about, website, email, category and profile photo remain manual.

## Templates on the allowed account

All six below were submitted as `en` / `UTILITY` with positional examples. On the final read in this task, all were **PENDING / UTILITY**, with no rejection reason. No existing template used any of these names, so no `_v2` was needed. Check [WhatsApp Manager](https://business.facebook.com/wa/manage/message-templates/?waba_id=3127769814093517&business_id=1661466505725654) for later review outcomes.

| Name | Template ID | Body variables |
| --- | --- | ---: |
| `booking_confirmation_v1` | `1550951273531982` | 4 |
| `reschedule_confirmation_v1` | `1694162105672191` | 4 |
| `booking_cancelled_v1` | `1031467692625347` | 4 |
| `booking_cancelled_by_business_v1` | `1142857765287661` | 4 |
| `owner_new_booking_v1` | `2058797591498722` | 5 |
| `owner_booking_changed_v1` | `2820609158333114` | 4 |

The unrelated `testing_2` (`en_US`, pending Utility) and `testing_one` (`en`, pending Marketing) remain untouched. The other Messaging Account has an approved `hello_world` (`en_US`, Utility), also untouched.

## Code and deployment boundary

- On the original `v1-booking` branch, `c82a6d91e5f0` had parent `b7e3f29c41aa`. The local integration reparents it to staging head `a81d7e4c902b`; **review and apply later** to an isolated test database before staging. It adds booking WhatsApp consent, minimal outbound message log, raw-webhook deduplication, and inbound metadata log.
- Booking create, customer cancel and customer reschedule routes queue applicable templates after commit. Owner new/changed alerts fall back to the existing email service if WhatsApp is unconfigured or fails. Customer messages require captured booking consent.
- Owner cancellation/reschedule, payment-not-received and session-cancellation routes do not exist on V1; their template triggers are not wired. The sender functions are available for those future routes.
- The webhook code exposes `GET/POST /api/v1/webhooks/whatsapp`. It checks the challenge token, verifies the raw-body SHA-256 signature, deduplicates exact deliveries, updates outbound status by provider message ID, and stores inbound message ID/type only.
- Existing V1 app deploys from another branch. This branch is not deployed by this task. Do not configure the Meta callback until code and migration are reviewed, deployed and the endpoint answers the challenge.
- Existing `backend/scripts/send_test_email.py` is unrelated to Meta. No script creates or checks Meta templates.

## Settings by name

`WHATSAPP_API_VERSION`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_API_TOKEN`, `WHATSAPP_APP_SECRET`, `WHATSAPP_WEBHOOK_VERIFY_TOKEN`, `PUBLIC_STOREFRONT_URL`, `WHATSAPP_BOOKING_CONFIRMATION_TEMPLATE`, `WHATSAPP_RESCHEDULE_CONFIRMATION_TEMPLATE`, `WHATSAPP_BOOKING_CANCELLED_TEMPLATE`, `WHATSAPP_BOOKING_CANCELLED_BY_BUSINESS_TEMPLATE`, `WHATSAPP_OWNER_NEW_BOOKING_TEMPLATE`, `WHATSAPP_OWNER_BOOKING_CHANGED_TEMPLATE`. Email fallback also requires `RESEND_API_KEY` and `EMAIL_FROM`. No values belong in Git or Vercel frontend settings.

Meta's [version schedule](https://developers.facebook.com/docs/graph-api/changelog/versions) shows `v25.0` supported until 29 July 2028; it is not the latest Graph API version. Meta's [error codes](https://developers.facebook.com/documentation/business-messaging/whatsapp/support/error-codes) and [signature guidance](https://developers.facebook.com/docs/graph-api/webhooks/getting-started) informed the retry and webhook handling.
Meta's [WhatsApp webhook overview](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview) confirms the inbound envelope, `messages` field, 3 MB payload allowance, and duplicate deliveries.


## 27 December 2026, Asia/Calcutta — Stage 1

Keep the owner alert template selection on v1 during staging. Review the four submitted templates and the environment callback before enabling real alerts. The application prepares customer drafts for the business to send. The local tests do not send WhatsApp messages.

See [Stage 1 founder setup](stage-1-founder-setup.md).
