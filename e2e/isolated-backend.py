"""Run the original integration suite exclusively in a new disposable localhost target."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys

root=Path(__file__).resolve().parents[1]
if Path.cwd()!=root/'backend' or not os.environ.get('TYPEIN_E2E_RUN_ID'):
    raise SystemExit(2)
safe=subprocess.run(['node',str(root/'e2e/local-target.cjs'),'runtime','full'],
                    cwd=root,capture_output=True,check=True)
port=int(json.loads(safe.stdout)['port'])
absent=root/'work'/'no-env-for-legacy'
if absent.exists():
    raise SystemExit(2)
os.environ.update(ENVIRONMENT='test',TAKE_INDIA_ENV_FILE=str(absent),
    TEST_DATABASE_URL=f'postgresql+asyncpg://typein_e2e@127.0.0.1:{port}/typein_mvp_e2e',
    ALLOW_TEST_DATABASE_RESET='true',JWT_SECRET_KEY=secrets.token_urlsafe(48),
    PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
sys.path.insert(0,str(root/'backend'))
import pytest
import asyncpg
connect=asyncpg.connect


async def local_only(*args,**kwargs):
    if (args or kwargs.get("host")!="127.0.0.1" or kwargs.get("port")!=port
        or kwargs.get("database")!="typein_mvp_e2e" or kwargs.get("user")!="typein_e2e"):
        raise RuntimeError("Refused unexpected target")
    return await connect(**kwargs)


asyncpg.connect=local_only
raise SystemExit(pytest.main(['tests','-p','pytest_asyncio.plugin','-p','no:cacheprovider',
                              '-q','--tb=line','--disable-warnings']))
