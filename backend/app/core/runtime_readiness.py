"""Production source/configuration guards. No provider calls or database writes."""

from urllib.parse import parse_qs, urlsplit

from app.core.config import DEFAULT_BILLING_TRIAL_DAYS

EXPECTED_SCHEMA_REVISION = "10ac00000006"
REQUIRED_SETTINGS = (
    "database_url",
    "direct_database_url",
    "jwt_secret_key",
    "sentry_dsn",
    "app_revision",
    "turnstile_secret_key",
    "resend_api_key",
    "email_from",
    "whatsapp_phone_number_id",
    "whatsapp_business_account_id",
    "whatsapp_api_token",
    "whatsapp_app_secret",
    "whatsapp_webhook_verify_token",
    "razorpay_key_id",
    "razorpay_key_secret",
    "razorpay_plan_id",
    "razorpay_webhook_secret",
)


def production_issues(settings):
    issues = {name.upper() for name in REQUIRED_SETTINGS if not getattr(settings, name)}
    if settings.cors_origins != ["https://typein.co", "https://app.typein.co"] and set(
        settings.cors_origins
    ) != {"https://typein.co", "https://app.typein.co"}:
        issues.add("CORS_ORIGINS")
    for name, expected in (
        ("public_api_url", "https://api.typein.co"),
        ("public_storefront_url", "https://typein.co"),
        ("public_dashboard_url", "https://app.typein.co"),
    ):
        if getattr(settings, name).rstrip("/") != expected:
            issues.add(name.upper())
    if settings.jwt_secret_key and len(settings.jwt_secret_key.get_secret_value()) < 32:
        issues.add("JWT_SECRET_KEY")
    if settings.razorpay_key_id and not settings.razorpay_key_id.startswith("rzp_live_"):
        issues.add("RAZORPAY_KEY_ID")
    if settings.billing_trial_days != DEFAULT_BILLING_TRIAL_DAYS:
        issues.add("BILLING_TRIAL_DAYS")
    if settings.billing_plan_amount_paise != 199900:
        issues.add("BILLING_PLAN_AMOUNT_PAISE")
    if settings.billing_grace_days != 3:
        issues.add("BILLING_GRACE_DAYS")
    if settings.allow_test_database_reset or settings.test_database_url:
        issues.add("ALLOW_TEST_DATABASE_RESET/TEST_DATABASE_URL")
    if settings.auth_cookie_domain not in {None, ".typein.co", "typein.co"}:
        issues.add("AUTH_COOKIE_DOMAIN")
    if settings.auth_cookie_samesite not in {"lax", "strict"}:
        issues.add("AUTH_COOKIE_SAMESITE")
    for name in ("database_url", "direct_database_url"):
        raw = getattr(settings, name)
        if raw:
            try:
                url = urlsplit(raw)
                if (
                    url.scheme not in {"postgres", "postgresql", "postgresql+asyncpg"}
                    or not (url.hostname or "").endswith(".neon.tech")
                    or parse_qs(url.query).get("sslmode") not in (["require"], ["verify-full"])
                ):
                    issues.add(name.upper())
            except ValueError:
                issues.add(name.upper())
    return sorted(issues)


def require_production_settings(settings):
    if settings.environment == "production":
        issues = production_issues(settings)
        if issues:
            raise RuntimeError("V1 production configuration requires review: " + ", ".join(issues))
