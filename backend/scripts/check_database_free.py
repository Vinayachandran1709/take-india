"""Run unit tests in a credential-free process, never database-backed fixtures.

Windows CMD: python -m scripts.check_database_free
Additional arguments are pytest selections/options, not environment values.
"""

import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    backend = Path(__file__).resolve().parents[1]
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
    return subprocess.run([
        sys.executable, "-m", "pytest", "unit_tests", "--confcutdir=unit_tests",
        "--ignore=unit_tests/test_waitlist.py", "-p", "pytest_asyncio.plugin",
        "-p", "unit_tests.no_io_guard", "-p", "no:cacheprovider", "-q", "--tb=short",
        *sys.argv[1:],
    ], cwd=backend, env=system, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
