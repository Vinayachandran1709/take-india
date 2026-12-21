"""Only via node e2e/verified-local.cjs seed. No URL, password or target arguments."""

import asyncio
import json
import logging
import os
import re
import secrets
import socket
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://127.0.0.1:3517"
API = "http://127.0.0.1:3999"
stage = "preflight"


def require(ok):
    if not ok:
        raise RuntimeError("Sandbox guard or assertion failed")


def sandbox():
    require(len(sys.argv) == 1 and Path.cwd() == ROOT)
    require(os.environ.get("TYPEIN_E2E_TARGET") == "full")
    require(re.fullmatch("[a-f0-9]{32}", os.environ.get("TYPEIN_E2E_RUN_ID", "")))
    require(
        not any(
            k.startswith(
                (
                    "DATABASE_",
                    "DIRECT_DATABASE_",
                    "TEST_DATABASE_",
                    "PG",
                    "RAZORPAY_",
                    "WHATSAPP_",
                    "RESEND_",
                    "SENTRY_",
                    "ENVIRONMENT",
                    "TAKE_INDIA_",
                    "JWT_",
                    "TURNSTILE_",
                )
            )
            for k in os.environ
        )
    )
    guard = subprocess.run(
        ["node", "e2e/local-target.cjs", "runtime", "full"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        timeout=45,
    )
    port = json.loads(guard.stdout)["port"]
    require(isinstance(port, int) and 54340 <= port <= 54439)
    marker = ROOT / "work" / "absent-sandbox-config"
    require(not marker.exists())
    os.environ.update(
        ENVIRONMENT="test",
        TAKE_INDIA_ENV_FILE=str(marker),
        JWT_SECRET_KEY=secrets.token_urlsafe(48),
        DATABASE_URL=f"postgresql+asyncpg://typein_e2e@127.0.0.1:{port}/typein_mvp_e2e",
        PUBLIC_API_URL=API,
        PUBLIC_DASHBOARD_URL=ORIGIN,
        CORS_ORIGINS=ORIGIN,
        PUBLIC_STOREFRONT_URL="http://127.0.0.1:3300",
    )
    sys.path.insert(0, str(ROOT / "backend"))
    logging.disable(logging.CRITICAL)
    import asyncpg

    original = asyncpg.connect
    connect = socket.socket.connect

    async def checked(*args, **kwargs):
        require(not args and not kwargs.get("dsn") and not kwargs.get("password"))
        require(kwargs.get("host") == "127.0.0.1" and kwargs.get("port") == port)
        require(
            kwargs.get("database") == "typein_mvp_e2e"
            and kwargs.get("user") == "typein_e2e"
        )
        return await original(**kwargs)

    def local(sock, address):
        require(address == ("127.0.0.1", port))
        return connect(sock, address)

    asyncpg.connect = checked
    # Install after asyncio has created its Windows wake-up socket pair.
    socket.socket.connect = local
    socket.socket.connect_ex = lambda *_: require(False)


async def launch():
    global stage
    sandbox()
    from app.core.database import engine
    from app.v1_main import app
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import text

    stage = "empty-schema"
    async with engine.connect() as conn:
        require(
            (await conn.execute(text("SELECT count(*) FROM merchants"))).scalar_one()
            == 0
        )
        require(
            (
                await conn.execute(text("SELECT version_num FROM alembic_version"))
            ).scalar_one()
            == "10ac00000006"
        )
    for yoga in (True, False):
        slug = "sunrise-pilot-yoga" if yoga else "mango-pilot-salon"
        stage = "signup"
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url=API,
            headers={"Origin": ORIGIN},
            trust_env=False,
        ) as client:
            signup = await client.post(
                "/api/v1/auth/signup",
                json={
                    "email": f"{slug}@example.com",
                    "password": secrets.token_urlsafe(32),
                },
            )
            require(signup.status_code == 201)
            require(signup.json()["merchant"]["billing"]["trial_ends_at"] is None)
            client.headers["X-CSRF-Token"] = signup.json()["csrf_token"]
            identity = {
                "business_name": "Sunrise Yoga" if yoga else "Mango Salon",
                "slug": slug,
                "owner_name": "Anu" if yoga else "Mira",
                "city": "Kochi" if yoga else "Pune",
                "business_vertical": "YOGA_DANCE" if yoga else "SALON",
                "phone_number": "9000000001" if yoga else "9000000002",
            }
            service = {
                "owner_provides_services": not yoga,
                "teacher_name": "Dev" if yoga else None,
                "service": {
                    "title": "Sunday sunrise yoga" if yoga else "Cut and style",
                    "category": "Classes" if yoga else "Hair",
                    "booking_mode": "BATCH" if yoga else "APPOINTMENT",
                    "price": "350" if yoga else "950",
                    "advance_token_amount": "0" if yoga else "200",
                    "duration_minutes": None if yoga else 60,
                    "max_capacity": 12 if yoga else None,
                },
                "classes": [
                    {
                        "day_of_week": 0,
                        "start_time": "06:00",
                        "end_time": "07:00",
                        "max_capacity": 12,
                    }
                ]
                if yoga
                else [],
            }
            if not yoga:
                service.update(
                    upi_id="synthetic@upi",
                    upi_payee_name="Synthetic Salon",
                    hours={
                        "days": [
                            {
                                "day_of_week": i,
                                "open_time": "10:00",
                                "close_time": "22:00",
                            }
                            for i in range(7)
                        ]
                    },
                )
            for step, data in (
                ("identity", identity),
                ("first-service", service),
                ("finish", {"change_cutoff_hours": 24}),
            ):
                stage = step
                response = await client.post("/api/v1/onboarding/" + step, json=data)
                require(response.status_code == 200)
            stage = "saved-state"
            saved = (await client.get("/api/v1/onboarding")).json()
            require(saved["merchant"]["onboarding_status"] == "complete")
            require(len(saved["hours"]) == 7)
            if yoga:
                sunday = next(day for day in saved["hours"] if day["day_of_week"] == 0)
                require(
                    not sunday["is_closed"] and sunday["open_time"].startswith("06:00")
                )
                require(saved["classes"][0]["staff_member_id"])
            else:
                require(len(saved["first_service"]["staff_member_ids"]) == 1)
                require(
                    all(day["close_time"].startswith("22:00") for day in saved["hours"])
                )
            stage = "storefront"
            require((await client.get("/api/v1/storefront/" + slug)).status_code == 200)
    stage = "database-verification"
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text("""
            SELECT m.business_vertical, m.trial_ends_at-m.trial_started_at, m.owner_staff_id,
                   s.advance_token_amount, s.max_capacity, s.duration_minutes
            FROM merchants m JOIN services s ON s.merchant_id=m.id ORDER BY m.business_vertical
        """)
            )
        ).all()
        require(len(rows) == 2 and all(row[1] == timedelta(days=14) for row in rows))
        require(
            rows[0][0] == "SALON"
            and rows[0][2]
            and rows[0][3] == 200
            and rows[0][5] == 60
        )
        require(rows[1][0] == "YOGA_DANCE" and rows[1][2] is None and rows[1][4] == 12)
        require(
            (
                await conn.execute(text("SELECT count(*) FROM billing_payments"))
            ).scalar_one()
            == 0
        )
        require(
            (await conn.execute(text("SELECT count(*) FROM message_log"))).scalar_one()
            == 0
        )
    await engine.dispose()
    print("PILOT_SANDBOX=PASS businesses=2 trial_days=14 payments=0 messages=0")


if __name__ == "__main__":
    try:
        asyncio.run(launch())
    except Exception:  # noqa: BLE001 - never print private request or database details
        print("PILOT_SANDBOX=REFUSED_OR_FAILED stage=" + stage)
        sys.exit(1)
