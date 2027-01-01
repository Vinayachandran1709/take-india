"""Which business may use a Release 4 feature. Both switches are off by default."""

from app.core.config import get_settings


def _allowed(merchant, enabled, testers, needed):
    if getattr(merchant, "is_demo_store", False) or not all(needed):
        return False
    return enabled or merchant.slug in testers or str(merchant.id) in testers


def instagram_allowed(merchant) -> bool:
    settings = get_settings()
    return _allowed(merchant, settings.instagram_dm_enabled, settings.instagram_dm_test_merchants, (
        settings.instagram_app_id, settings.instagram_app_secret,
        settings.instagram_login_config_id, settings.credential_encryption_key,
    ))


def customer_messages_configured() -> bool:
    """False in a place that never set the feature up, so an event needs no extra query."""
    settings = get_settings()
    return bool(
        settings.meta_app_id and settings.whatsapp_app_secret
        and settings.whatsapp_signup_config_id and settings.credential_encryption_key
        and (settings.customer_messages_enabled or settings.customer_messages_test_merchants)
    )


def customer_messages_allowed(merchant) -> bool:
    settings = get_settings()
    return _allowed(
        merchant, settings.customer_messages_enabled, settings.customer_messages_test_merchants,
        (customer_messages_configured(),),
    )
