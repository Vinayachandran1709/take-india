"""Write the reviewed SQL files for the current migration. No database is opened.

python scripts/release_sql.py          write the files and print their SHA-256
python scripts/release_sql.py --print staging|production|rollback|downgrade [release number]
"""

import hashlib
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FOLDER = ROOT / "docs/migrations"
# Released steps are fixed. Only the last one is written again.
RELEASES = {3: ("10ac00000008", "10ac00000009"), 4: ("10ac00000009", "10ac00000010")}
CURRENT = max(RELEASES)
HEAD = RELEASES[CURRENT][1]
STAGING_BUSINESS = "stage-one-test"
ROLLBACK_LOCKS = """-- Nobody can add Release 4 data between the check below and the end of this file.
LOCK TABLE merchants, bookings, customers, client_plans, services, customer_message_tasks,
    instagram_connections, instagram_logins, instagram_auto_dms, instagram_comments,
    whatsapp_connections, customer_messages IN ACCESS EXCLUSIVE MODE;
"""


def alembic(direction, span):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1",
           "TAKE_INDIA_ENV_FILE": str(ROOT / "work/__disabled_env_file__"),
           "PYTHONPATH": str(ROOT / "work/python-deps")}
    return subprocess.run([sys.executable, "-m", "alembic", direction, span, "--sql"],
                          cwd=ROOT / "backend", env=env, check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout


def place_guard(place, title):
    staging = place == "staging"
    return f"""BEGIN;

-- {title}

-- Give up after 10 seconds instead of making the app wait.
SET LOCAL lock_timeout = '10s';

DO $$ BEGIN
    IF {'NOT ' if staging else ''}EXISTS (SELECT FROM merchants WHERE slug = '{STAGING_BUSINESS}') THEN
        RAISE EXCEPTION 'Wrong database: this file is for {place}. Nothing was changed.';
    END IF;
END $$;
"""


def release_sql(place, raw=None, release=CURRENT):
    """One transaction that stops without any change in the wrong database or version."""
    from scripts.verify_release_gates import guarded_sql

    before, after = RELEASES[release]
    sql = guarded_sql(raw or alembic("upgrade", f"{before}:{after}"), before, after)
    title = f"typein Release {release}, {place.upper()} database only."
    return sql.replace("BEGIN;\n", place_guard(place, title), 1)


def downgrade_sql(raw=None, release=CURRENT):
    from scripts.verify_release_gates import guarded_sql

    before, after = RELEASES[release]
    return guarded_sql(raw or alembic("downgrade", f"{after}:{before}"), after, before)


def rollback_sql(raw=None):
    """The way back in production. It changes nothing when any Release 4 data exists."""
    before, after = RELEASES[CURRENT]
    title = (f"typein Release {CURRENT}, PRODUCTION database only: "
             f"the way back to schema {before}.\n"
             f"-- It stops and changes nothing when any Release {CURRENT} data exists.")
    sql = downgrade_sql(raw).replace("BEGIN;\n", place_guard("production", title), 1)
    marker = f"-- Running downgrade {after} -> {before}\n"
    if sql.count(marker) != 1:
        raise ValueError("Expected one downgrade step")
    return sql.replace(marker, ROLLBACK_LOCKS + "\n" + marker)


def current_files():
    from scripts.verify_release_gates import guarded_sql

    old, (before, after) = "9e72b1a430c6", RELEASES[CURRENT]
    steps = (("upgrade", f"{old}:head"), ("downgrade", f"head:{old}"), ("upgrade", "head"),
             ("upgrade", f"{before}:{after}"), ("downgrade", f"{after}:{before}"))
    with ThreadPoolExecutor() as pool:
        up, down, full, step, back = pool.map(lambda item: alembic(*item), steps)
    return {
        "pilot_upgrade.sql": guarded_sql(up, old, HEAD),
        "pilot_downgrade.sql": guarded_sql(down, HEAD, old),
        "pilot_disposable_full_schema.sql": guarded_sql(full, None, HEAD),
        f"release_{CURRENT}_staging.sql": release_sql("staging", step),
        f"release_{CURRENT}_production.sql": release_sql("production", step),
        f"release_{CURRENT}_production_rollback.sql": rollback_sql(back),
    }


def main(arguments):
    if arguments[:1] == ["--print"]:
        what, release = arguments[1], int(arguments[2]) if len(arguments) > 2 else CURRENT
        if what == "downgrade":
            sql = downgrade_sql(release=release)
        elif what == "rollback" and release == CURRENT:
            sql = rollback_sql()
        else:
            sql = release_sql(what, release=release)
        print(sql, end="")
        return
    for name, sql in current_files().items():
        (FOLDER / name).write_bytes(sql.encode())
        print(hashlib.sha256(sql.encode()).hexdigest(), name)


if __name__ == "__main__":
    main(sys.argv[1:])
