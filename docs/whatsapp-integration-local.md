# Local WhatsApp integration review

This branch starts at Railway staging source commit `ad3be897` on
`codex/railway-migration`. It incorporates `8d7e358`, `e8a1381`, `8818e67`,
and `d810314` in order. This review was local only: no database was contacted,
no migration was applied, and no service was deployed or message sent.

## Conflict resolutions

| File or behavior | Resolution |
| --- | --- |
| `backend/.env.example` | Restored the staging version by path, without opening or diffing it. No `.env*` file is part of these commits. |
| `backend/app/core/config.py` | Kept staging's Graph API default (`v26.0`) and existing `META_*` webhook settings; added separate WhatsApp webhook and template settings. Direct `Settings()` no longer loads a file implicitly; production `get_settings()` retains its explicit file behavior. |
| `backend/app/services/booking_service.py` | Kept the three-successful-bookings-per-phone limit and owner override while storing opt-in consent on the booking. |
| `backend/app/v1_main.py` | Mounted both `/api/v1/webhooks/meta` and `/api/v1/webhooks/whatsapp`. Kept `/health` and `/ready`. |
| `backend/app/api/v1/confirmed_bookings.py` | Combined staging's owner/manual booking authorization and booking limit with the WhatsApp notification tasks. |
| Billing, booking-model and waitlist unit tests | Retained their assertions and updated the expected Alembic head to the integrated revision. |
| `docs/meta-phase-3-prep.md` | Retained the staging checklist and linked the newer WhatsApp handoff. |
| Storefront booking form and service page | No text conflict. The original consent wording remains; the form sends `whatsapp_consent`, and booking creation records `whatsapp_consent_at` only when checked. |
| Trial reminders, subscription grace and Railway entrypoints | No WhatsApp cherry-pick changed these staging paths. |

The staging-only authenticated `/bookings/manual` route persists opt-in consent
through the shared booking service. It does not currently enqueue a customer
WhatsApp confirmation; the original notification commit wired the public
`/bookings/initiate` route. Review this route before enabling sends on staging.

## Migration design

Staging revision `e913f6b2a004` already owns `meta_webhook_events`, keyed by
`body_sha256` with a processing status. The original WhatsApp revision tried to
create that name with a different schema keyed by UUID and `event_key`. Sharing
that table would also let a delivery recorded by one endpoint suppress processing
at the other. Revision `c82a6d91e5f0` now follows staging head `a81d7e4c902b`
and creates `whatsapp_webhook_events` for WhatsApp delivery deduplication. The
existing Meta table and route are unchanged. The WhatsApp webhook model and
route use the new table. Downgrade removes only the WhatsApp revision's tables,
index and consent column; it leaves `meta_webhook_events` intact.

The [offline SQL preview](migrations/c82a6d91e5f0_whatsapp_preview.sql) assumes
the target database has already reached `a81d7e4c902b`. The current staging
database revision was not checked in this local task.

## Backend setting names

Add these names to the intended Railway backend service when enabling the
integration. Keep credential values out of Git, frontend variables and logs.

| Name | Purpose |
| --- | --- |
| `WHATSAPP_PHONE_NUMBER_ID` | Sender's Meta phone-number identifier. |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | Intended messaging account identifier for operations and verification. |
| `WHATSAPP_API_TOKEN` | Backend credential for Graph API sending. |
| `WHATSAPP_API_VERSION` | Graph API version for sending; staging's code default remains `v26.0`. |
| `WHATSAPP_APP_SECRET` | Signature verification for `/api/v1/webhooks/whatsapp`. |
| `WHATSAPP_WEBHOOK_VERIFY_TOKEN` | GET verification challenge for that WhatsApp callback. |
| `PUBLIC_STOREFRONT_URL` | Base URL used to construct customer manage links. |
| `WHATSAPP_BOOKING_CONFIRMATION_TEMPLATE` | Customer booking confirmation template name. |
| `WHATSAPP_RESCHEDULE_CONFIRMATION_TEMPLATE` | Customer reschedule template name. |
| `WHATSAPP_BOOKING_CANCELLED_TEMPLATE` | Customer cancellation template name. |
| `WHATSAPP_BOOKING_CANCELLED_BY_BUSINESS_TEMPLATE` | Owner cancellation template name for customers. |
| `WHATSAPP_OWNER_NEW_BOOKING_TEMPLATE` | New-booking alert template name for the owner. |
| `WHATSAPP_OWNER_BOOKING_CHANGED_TEMPLATE` | Booking-change alert template name for the owner. |

Existing `META_APP_SECRET` and `META_WEBHOOK_VERIFY_TOKEN` continue to control
the separate `/api/v1/webhooks/meta` endpoint. Existing `RESEND_API_KEY` and
`EMAIL_FROM` settings support the owner email fallback. No setting values are
recorded here.

## Before staging migration or deployment

- Verify the staging database's actual Alembic revision without exposing its
  connection details. The local SQL preview does not establish that state.
- Review the additive SQL and run database-backed tests only on an isolated
  disposable database before applying it to staging.
- Confirm the intended Meta account, approved templates and callback mapping.
  The two webhook paths have independent verification settings and inboxes.
- Configure backend setting names as needed, then test the staging deployment
  and provider delivery under a separate authorization. No live send was made.
