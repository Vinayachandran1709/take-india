"""Write the reviewed SQL files for the current migration. No database is opened.

python scripts/release_sql.py          write the files and print their SHA-256
python scripts/release_sql.py --print staging|production|downgrade
"""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FOLDER = ROOT / "docs/migrations"
BEFORE, HEAD = "10ac00000008", "10ac00000009"
STAGING_BUSINESS = "stage-one-test"


def alembic(direction, span):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1",
           "TAKE_INDIA_ENV_FILE": str(ROOT / "work/__disabled_env_file__"),
           "PYTHONPATH": str(ROOT / "work/python-deps")}
    return subprocess.run([sys.executable, "-m", "alembic", direction, span, "--sql"],
                          cwd=ROOT / "backend", env=env, check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout


def release_sql(place, raw=None):
    """One transaction that stops without any change in the wrong database or version."""
    from scripts.verify_release_gates import guarded_sql

    sql = guarded_sql(raw or alembic("upgrade", f"{BEFORE}:{HEAD}"), BEFORE, HEAD)
    staging = place == "staging"
    guard = f"""BEGIN;

-- typein Release 3, {place.upper()} database only.

-- Give up after 10 seconds instead of making the app wait.
SET LOCAL lock_timeout = '10s';

DO $$ BEGIN
    IF {'NOT ' if staging else ''}EXISTS (SELECT FROM merchants WHERE slug = '{STAGING_BUSINESS}') THEN
        RAISE EXCEPTION 'Wrong database: this file is for {place}. Nothing was changed.';
    END IF;
END $$;
"""
    return sql.replace("BEGIN;\n", guard, 1)


def pilot_files():
    from scripts.verify_release_gates import guarded_sql

    old = "9e72b1a430c6"
    return {
        "pilot_upgrade.sql": guarded_sql(alembic("upgrade", f"{old}:head"), old, HEAD),
        "pilot_downgrade.sql": guarded_sql(alembic("downgrade", f"head:{old}"), HEAD, old),
        "pilot_disposable_full_schema.sql": guarded_sql(alembic("upgrade", "head"), None, HEAD),
    }


def main(arguments):
    if arguments[:1] == ["--print"]:
        from scripts.verify_release_gates import guarded_sql

        print(guarded_sql(alembic("downgrade", f"{HEAD}:{BEFORE}"), HEAD, BEFORE)
              if arguments[1] == "downgrade" else release_sql(arguments[1]), end="")
        return
    files = pilot_files() | {f"release_3_{place}.sql": release_sql(place)
                             for place in ("staging", "production")}
    for name, sql in files.items():
        (FOLDER / name).write_bytes(sql.encode())
        print(hashlib.sha256(sql.encode()).hexdigest(), name)


if __name__ == "__main__":
    main(sys.argv[1:])
