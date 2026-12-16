"""Run unit tests in a credential-free process, never database-backed fixtures.

Windows CMD: python -m scripts.check_database_free
Additional arguments are pytest selections/options, not environment values.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    backend = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-k", default=None, help="Select tests within the fixed DB-free suite")
    parser.add_argument("--collect-only", action="store_true")
    parser.add_argument("--basetemp", type=Path)
    args = parser.parse_args()
    options = []
    if args.k is not None:
        options += ["-k", args.k]
    if args.collect_only:
        options.append("--collect-only")
    if args.basetemp is not None:
        target = args.basetemp.resolve()
        permitted = (backend.parent / "work").resolve()
        if not target.is_relative_to(permitted) or target == permitted:
            parser.error("Temporary output must be a child of this checkout's work directory")
        target.parent.mkdir(parents=True, exist_ok=True)
        options += ["--basetemp", str(target)]
    disabled = backend / "__NO_ENV_FILE_FOR_UNIT_CHECKS__"
    if disabled.exists():
        print("UNIT_CHECK=REFUSED environment-file guard")
        return 1
    names = (
        "PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "COMSPEC", "PATHEXT",
        "LOCALAPPDATA", "APPDATA", "USERPROFILE", "PROGRAMFILES", "SYSTEMDRIVE",
        "PROGRAMDATA", "ALLUSERSPROFILE", "HOMEDRIVE", "HOMEPATH",
    )
    system = {name: os.environ[name] for name in names if name in os.environ}
    system.update({
        "TAKE_INDIA_ENV_FILE": str(disabled), "ENVIRONMENT": "test",
        "CORS_ORIGINS": "https://app.typein.co,http://localhost:5173",
        "PYTHONDONTWRITEBYTECODE": "1", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    })
    local_dependencies = backend.parent / "work" / "python-deps"
    if local_dependencies.is_dir():
        system["PYTHONPATH"] = str(local_dependencies)
    return subprocess.run([
        sys.executable, "-m", "pytest", "unit_tests", "--confcutdir=unit_tests",
        "--ignore=unit_tests/test_waitlist.py", "-p", "pytest_asyncio.plugin",
        "-p", "unit_tests.no_io_guard", "-p", "no:cacheprovider", "-q", "--tb=short",
        *options,
    ], cwd=backend, env=system, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
