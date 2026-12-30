"""Show the partner link numbers and the commission by creator and month. Read only.

python -m app.jobs.affiliate_numbers
"""

import asyncio
from pathlib import Path

from sqlalchemy import text

QUERY = Path(__file__).with_suffix(".sql").read_text(encoding="utf-8")
COMMISSION = Path(__file__).with_name("affiliate_commission.sql").read_text(encoding="utf-8")


async def numbers(db, query=QUERY):
    await db.execute(text("SET TRANSACTION READ ONLY"))
    return [dict(row) for row in (await db.execute(text(query))).mappings()]


async def main():
    from app.core.database import SessionLocal, engine

    if SessionLocal is None:
        print("The database is not set up here.")
        return 2
    try:
        async with SessionLocal() as db, db.begin():
            rows = await numbers(db)
            months = await numbers(db, COMMISSION)
    finally:
        await engine.dispose()
    if not rows:
        print("No business has signed up through a partner link yet.")
    for row in rows:
        print(", ".join(f"{name}: {value}" for name, value in row.items()))
    print("Commission by creator and month:" if months else "No partner commission yet.")
    for row in months:
        print(", ".join(f"{name}: {value}" for name, value in row.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
