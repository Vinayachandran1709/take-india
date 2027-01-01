import os
from functools import lru_cache
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_BILLING_TRIAL_DAYS = 7


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    sentry_dsn: SecretStr | None = None
    app_revision: str | None = Field(default=None, pattern=r"^[a-f0-9]{7,40}$")
    database_url: str | None = None
    direct_database_url: str | None = None
    test_database_url: str | None = None
    allow_test_database_reset: bool = False
    credential_encryption_key: SecretStr | None = None
    public_api_url: str = "http://localhost:8000"
    whatsapp_phone_number_id: str | None = None
    whatsapp_business_account_id: str | None = None
    whatsapp_api_token: SecretStr | None = None
    whatsapp_api_version: str = "v26.0"
    meta_app_secret: SecretStr | None = None
    meta_webhook_verify_token: SecretStr | None = None
    whatsapp_app_secret: SecretStr | None = None
    whatsapp_webhook_verify_token: SecretStr | None = None
    public_storefront_url: str = "https://typein.co"
    public_dashboard_url: str = "https://app.typein.co"
    turnstile_secret_key: SecretStr | None = None
    auth_cookie_domain: str | None = None
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    whatsapp_booking_confirmation_template: str = "booking_confirmation_v1"
    whatsapp_reschedule_confirmation_template: str = "reschedule_confirmation_v1"
    whatsapp_booking_cancelled_template: str = "booking_cancelled_v1"
    whatsapp_booking_cancelled_by_business_template: str = "booking_cancelled_by_business_v1"
    whatsapp_owner_new_booking_template: str = "owner_new_booking_v1"
    whatsapp_owner_booking_changed_template: str = "owner_booking_changed_v1"
    owner_alert_template_set: Literal["v1", "v2"] = "v1"
    owner_alert_delivery_enabled: bool = False
    owner_day_whatsapp_enabled: bool = False
    whatsapp_owner_new_booking_button_template: str = "owner_new_booking_v2"
    whatsapp_owner_booking_changed_button_template: str = "owner_booking_changed_v3"
    whatsapp_owner_day_template: str = "owner_day_summary_v1"
    whatsapp_owner_payment_check_template: str = "owner_payment_check_v1"
    whatsapp_owner_payment_reminder_template: str = "owner_payment_reminder_v1"
    whatsapp_public_number: str | None = None
    media_s3_endpoint_url: str | None = None
    media_s3_bucket: str | None = None
    media_s3_access_key_id: SecretStr | None = None
    media_s3_secret_access_key: SecretStr | None = None
    media_public_base_url: str | None = None
    resend_api_key: SecretStr | None = None
    email_from: str | None = None
    trial_reminder_delivery_enabled: bool = False
    trial_reminder_test_recipient: str | None = None
    trial_reminder_merchant_slug: str | None = Field(
        default=None, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=100,
    )
    affiliate_tracking_enabled: bool = False
    affiliate_commission_mode: Literal["first_payment", "every_payment"] = "first_payment"
    affiliate_campaign_id: str | None = None
    affiliate_api_key: SecretStr | None = None
    affiliate_api_url: str = "https://app.referralrocket.io/api/v1"
    affiliate_alert_email: str | None = None
    # Release 4. The switches are off, and the lists name the only businesses that may test.
    customer_messages_enabled: bool = False
    customer_messages_test_merchants: Annotated[list[str], NoDecode] = []
    instagram_dm_enabled: bool = False
    instagram_dm_test_merchants: Annotated[list[str], NoDecode] = []
    meta_app_id: str | None = None
    whatsapp_signup_config_id: str | None = None
    # App ID and App secret under App settings > Basic of the separate Instagram app.
    instagram_app_id: str | None = None
    instagram_app_secret: SecretStr | None = None
    # The configuration under API setup with Unified login. It holds the permissions.
    instagram_login_config_id: str | None = None
    instagram_webhook_verify_token: SecretStr | None = None
    razorpay_key_id: str | None = None
    razorpay_key_secret: SecretStr | None = None
    razorpay_webhook_secret: SecretStr | None = None
    razorpay_plan_id: str | None = None
    razorpay_legacy_plan_id: str | None = None
    billing_trial_days: int = Field(default=DEFAULT_BILLING_TRIAL_DAYS, ge=0, le=3650)
    billing_plan_amount_paise: int = Field(default=199900, gt=0)
    billing_total_count: int = Field(default=120, gt=0)
    billing_grace_days: int = Field(default=3, ge=0, le=30)

    jwt_secret_key: SecretStr | None = None
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=60, gt=0)

    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://localhost:5173",
    ]
    app_timezone: str = "Asia/Kolkata"
    booking_hold_minutes: int = Field(default=10, gt=0)

    @field_validator("cors_origins", "customer_messages_test_merchants",
                     "instagram_dm_test_merchants", mode="before")
    @classmethod
    def parse_comma_list(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("app_timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("APP_TIMEZONE must be a valid IANA timezone") from exc
        return value


@lru_cache
def get_settings() -> Settings:
    mode = os.environ.get("ENVIRONMENT", "development")
    return Settings(_env_file=None if mode == "production" else os.environ.get(
        "TAKE_INDIA_ENV_FILE", ".env") or None)
