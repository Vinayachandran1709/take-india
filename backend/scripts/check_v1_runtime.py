"""Names-only, non-connecting owner production check. Never loads environment files."""

import sys

from app.core.config import Settings
from app.core.runtime_readiness import REQUIRED_SETTINGS, production_issues


def main():
    try:
        settings = Settings(_env_file=None)
        issues = production_issues(settings)
    except Exception:
        print("RUNTIME_CHECK=FAILED configuration parsing; values withheld")
        return 1
    for name in REQUIRED_SETTINGS:
        state = "PRESENT" if getattr(settings, name) else "MISSING"
        print(f"{name.upper()}={state}")
    for name in issues:
        print(f"REVIEW_REQUIRED={name}")
    print("RUNTIME_CHECK=" + ("FAILED" if issues else "PASS"))
    return bool(issues)


if __name__ == "__main__":
    sys.exit(main())
