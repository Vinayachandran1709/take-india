"""Check private photo storage configuration, optionally using a disposable object."""

import argparse
import json
import os
from uuid import uuid4


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check-config", action="store_true")
    action.add_argument("--round-trip", action="store_true")
    parser.add_argument("--confirm-bucket")
    args = parser.parse_args(argv)
    os.environ["TAKE_INDIA_ENV_FILE"] = ""

    from app.core.config import get_settings
    from app.services.media import get_storage, media_config

    settings = get_settings()
    flags = media_config(settings)
    if args.check_config:
        print(json.dumps(flags, sort_keys=True))
        return 0 if all(flags.values()) else 2
    if not all(flags.values()) or args.confirm_bucket != settings.media_s3_bucket:
        print("MEDIA_ROUND_TRIP=FAIL")
        return 2
    status = 1
    key = "setup-check/" + str(uuid4()) + ".txt"
    content = b"typein private storage check"
    try:
        storage = get_storage()
        try:
            storage.put(key, content, content_type="text/plain")
            result = storage.read(key)
            status = 0 if result is not None and result.content == content else 1
        finally:
            storage.delete(key)
    except Exception:
        status = 1
    print("MEDIA_ROUND_TRIP=" + ("PASS" if status == 0 else "FAIL"))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
