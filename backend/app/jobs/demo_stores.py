"""Create or update typein's nine demo stores. It only checks unless you add --apply.

It stops without any change if a business that is not a demo store uses one of the names.
"""

import argparse
import asyncio
import json
import os


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    return parser.parse_args(argv)


async def main(argv=None):
    args = arguments(argv)
    os.environ["TAKE_INDIA_ENV_FILE"] = ""
    from app.core import observability

    try:
        from app.core.clock import utc_now
        from app.core.config import get_settings
        from app.core.database import SessionLocal, engine
        from app.services.demo_upkeep import NotADemoStore, create_demo_stores

        observability.initialize_error_reporting(get_settings())
        if SessionLocal is None:
            print("DEMO_STORES=REFUSED configuration")
            return 2
        try:
            async with SessionLocal() as db:
                try:
                    report = await create_demo_stores(db, utc_now())
                except NotADemoStore as error:
                    await db.rollback()
                    print(f"DEMO_STORES=REFUSED {error} belongs to another business")
                    return 2
                if args.apply:
                    await db.commit()
                else:
                    await db.rollback()
        finally:
            await engine.dispose()
    except Exception as error:
        observability.report_job_error(error)
        print("DEMO_STORES=REFUSED configuration_or_execution")
        return 2
    print(json.dumps({"mode": "saved" if args.apply else "check_only", **report}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
