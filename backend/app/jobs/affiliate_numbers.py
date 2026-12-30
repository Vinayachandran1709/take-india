"""Show the partner link numbers. Read only.

python -m app.jobs.affiliate_numbers
"""

import asyncio
from pathlib import Path

from sqlalchemy import text

QUERY = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")


async def numbers(db):
    await db.execute(text("SET TRANSACTION READ ONLY"))
    return [dict(row) for row in (await db.execute(text(QUERY))).mappings()]


async def main():
    from app.core.database import SessionLocal, engine

    if SessionLocal is None:
        print("The database is not set up here.")
        return 2
    try:
        async with SessionLocal() as db, db.begin():
            rows = await numbers(db)
    finally:
        await engine.dispose()
    if not rows:
        print("No business has signed up through a partner link yet.")
    for row in rows:
        print(", ".join(f"{name}: {value}" for name, value in row.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
