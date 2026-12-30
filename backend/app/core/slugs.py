"""Public storefront names that must not be assigned to merchants."""

RESERVED_SLUGS = frozenset(
    {
        "admin", "api", "app", "auth", "billing", "booking", "bookings",
        "contact", "dashboard", "help", "login", "manage", "payments",
        "privacy", "pricing", "signup", "staff", "support", "terms",
        "typein", "webhook", "webhooks", "www",
        "refund-policy", "shipping-policy", "about", "onboarding", "forgot-password",
        "reset-password",
    }
)


def is_reserved_slug(slug: str) -> bool:
    # Names that start with "demo" belong to typein's own demo stores.
    return slug.lower() in RESERVED_SLUGS or slug.lower().startswith("demo")
