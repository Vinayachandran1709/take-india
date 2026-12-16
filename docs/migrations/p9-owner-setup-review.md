# Owner sessions and onboarding — local review, 16 December 2026

Unapplied revision `8c4a0e71d925`, parent `d6f8a2c071bb`. One head. Upgrade preview: `8c4a0e71d925_owner_setup.sql`; SHA-256 `9A2C49AADA8BFAF41B6C79BF8893A1CB228ED49EDD8B9522E4E09EFAC8CDD73B`.

Existing merchants are marked complete before the new-account default becomes profile. Existing business enums, slugs, links and trials are retained. Six presentation types map to existing core enums, with no guessed backfill. The first-service pointer has a tenant composite foreign key. Sessions and reset records store hashes only; no raw refresh/reset value is persisted. The downgrade refuses session/reset/setup/security history rather than silently restoring credentials or erasing progress. Preview generation was offline with environment-file loading disabled; no database was contacted and no migration was applied. The new revision still requires owner review, isolated rehearsal and application.

Browser auth uses HttpOnly cookies with an absolute 30-day refresh lifetime, server revocation and raw-token rotation. Cookie mutations require an approved Origin plus a session-bound CSRF header. Production cookies are Secure; the approved typein domain can share cookies. Railway/Vercel preview hosts are cross-site: the owner must review the intended domains and cookie policy privately before go-live. Do not loosen CORS to wildcard or assume third-party cookies work on every browser. Prefer the reviewed API subdomain for production. JWT/session configuration remains backend-only.

Password reset uses the existing Resend helper after commit. Reset URLs put the single-use 30-minute token in the fragment; the dashboard removes it from the visible URL on load. Reset revokes existing sessions and historical bearer credentials. No reset token or account-existence response is returned. Provider delivery remains unverified and requires separately authorized owner evidence.

New credentials-only signup resumes server-side through identity, first appointment/class and unified policy. Draft accounts remain private; existing accounts keep working. The public signup flag is unchanged. Optional profile image URLs, Maps and UPI are a later dashboard checklist, not extra onboarding screens. No invitation system or identity provider was added.

New configuration names: `PUBLIC_DASHBOARD_URL`, `AUTH_COOKIE_DOMAIN`, `AUTH_COOKIE_SAMESITE`. Existing `PUBLIC_API_URL`, `CORS_ORIGINS`, `JWT_SECRET_KEY`, `RESEND_API_KEY` and `EMAIL_FROM` remain private backend settings. No environment file was read or changed.
