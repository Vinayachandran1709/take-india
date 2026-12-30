"""Partner links and ReferralRocket calls on real PostgreSQL with a fake ReferralRocket."""

import hashlib
import hmac
import json
import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.api.dependencies import get_clock
from app.core import auth_limits
from app.core.config import get_settings
from app.jobs.affiliate_numbers import COMMISSION, numbers
from app.jobs.data_deletion import erase_merchant
from app.models import AffiliateDelivery, BillingPayment, ContactCheck, Merchant
from app.services import affiliate
from app.services.session_service import token_hash
from app.v1_main import app
from tests.helpers import merchant
from tests.test_vertical_workflows import v1_client as v1_client

NOW = datetime.now(UTC).replace(microsecond=0)
EMAIL = "partner-shop@example.com"
ON = {
    "affiliate_tracking_enabled": True, "affiliate_campaign_id": "campaign",
    "affiliate_api_key": SecretStr("synthetic-key"), "affiliate_commission_mode": "first_payment",
    "affiliate_alert_email": "founder@example.com",
    "razorpay_webhook_secret": SecretStr("synthetic-webhook"),
    "razorpay_key_id": "rzp_test_synthetic", "razorpay_key_secret": SecretStr("synthetic"),
}


@pytest.fixture(autouse=True)
def tracking(monkeypatch):
    # Billing events stay in the database, so each test uses its own ids.
    monkeypatch.setattr(affiliate, "test_run", uuid4().hex, raising=False)
    monkeypatch.setattr(auth_limits, "limiter", auth_limits.AuthRateLimiter())
    for name, value in ON.items():
        monkeypatch.setattr(get_settings(), name, value)


class Rocket:
    """A fake ReferralRocket. `answers` holds status codes or errors for the next POST calls."""

    def __init__(self, *answers, people=None):
        self.answers, self.people, self.calls = list(answers), people or {}, []

    def __call__(self, request):
        assert request.headers["x-api-key"] == "synthetic-key"
        if request.method == "GET":
            person = self.people.get(request.url.params["email"])
            return httpx.Response(200, json=person) if person else httpx.Response(404, json={})
        body = json.loads(request.content)
        self.calls.append((request.url.path.rsplit("/", 1)[1], body))
        answer = self.answers.pop(0) if self.answers else 200
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(answer, json={})


async def deliver(session_maker, rocket, now=NOW):
    return await affiliate.deliver_due(session_maker, now, httpx.MockTransport(rocket))


async def sign_up(client, email=EMAIL, **referral):
    app.dependency_overrides[get_clock] = lambda: lambda: NOW
    answer = await client.post(
        "/api/v1/auth/signup", json={"email": email, "password": "password123", **referral})
    assert answer.status_code == 201, answer.text
    assert "referral" not in answer.text
    client.cookies.clear()
    return answer


async def account(db, email=EMAIL):
    return await db.scalar(select(Merchant).where(Merchant.email == email)
                           .execution_options(populate_existing=True))


async def confirm(client, db, email=EMAIL):
    row, raw = await account(db, email), (uuid4().hex * 2)[:43]
    db.add(ContactCheck(merchant_id=row.id, channel="EMAIL", target=email,
                        token_hash=token_hash(raw), created_at=NOW,
                        expires_at=NOW + timedelta(hours=1)))
    await db.commit()
    first = await client.post("/api/v1/auth/verify-email", json={"token": raw})
    assert first.status_code == 200, first.text
    await client.post("/api/v1/auth/verify-email", json={"token": raw})


async def subscribe(db, email=EMAIL):
    row = await account(db, email)
    row.razorpay_subscription_id = "sub_" + affiliate.test_run
    row.subscription_plan_id, row.subscription_amount_paise = "plan_partner", 199900
    await db.commit()


async def razorpay(client, event, event_id, payment="pay_1", at=NOW, **changes):
    body = json.dumps({
        "event": event, "created_at": int(at.timestamp()), "payload": {
            "subscription": {"entity": {
                "id": "sub_" + affiliate.test_run, "plan_id": "plan_partner", "quantity": 1,
                "current_end": int((at + timedelta(days=30)).timestamp())}},
            "payment": {"entity": {
                "id": payment, "amount": 199900, "currency": "INR", "status": "captured",
                "created_at": int(at.timestamp()), **changes}},
        }}).encode()
    signature = hmac.new(b"synthetic-webhook", body, hashlib.sha256).hexdigest()
    answer = await client.post("/api/v1/webhooks/razorpay", content=body, headers={
        "X-Razorpay-Signature": signature, "x-razorpay-event-id": event_id + affiliate.test_run})
    assert answer.status_code == 200, answer.text
    return answer.json()["status"]


async def rows(db, kind):
    return list(await db.scalars(select(AffiliateDelivery).where(AffiliateDelivery.kind == kind)
                                 .order_by(AffiliateDelivery.created_at)
                                 .execution_options(populate_existing=True)))


# Saving the code ---------------------------------------------------------------------


async def test_sign_up_saves_the_code_and_its_date(v1_client, db):
    seen = NOW - timedelta(days=59)
    await sign_up(
        v1_client, referral_code="Creator_1-A", referral_captured_at=int(seen.timestamp()))
    saved = await account(db)
    assert (saved.referral_code, saved.referral_captured_at) == ("Creator_1-A", seen)
    # Opening another creator's link later, then signing in, changes nothing.
    answer = await v1_client.post("/api/v1/auth/login", json={
        "email": EMAIL, "password": "password123", "referral_code": "Second"})
    assert answer.status_code == 200
    assert (await account(db)).referral_code == "Creator_1-A"


@pytest.mark.parametrize("referral", [
    {}, {"referral_code": ""}, {"referral_code": "a" * 65}, {"referral_code": "a" * 5000},
    {"referral_code": "<script>alert(1)</script>"}, {"referral_code": "good\n"},
    {"referral_code": "a b"}, {"referral_code": "é"}, {"referral_code": ["A"]},
    {"referral_code": 7}, {"referral_code": None},
    {"referral_code": "OLD", "referral_captured_at": int((NOW - timedelta(days=60)).timestamp())},
    {"referral_code": "ODD", "referral_captured_at": "yesterday"},
    {"referral_code": "ODD", "referral_captured_at": 10 ** 30},
    {"referral_code": "ODD", "referral_captured_at": -(10 ** 30)},
])
async def test_wrong_or_expired_codes_are_ignored_without_an_error(v1_client, db, referral):
    await sign_up(v1_client, **referral)
    saved = await account(db)
    assert (saved.referral_code, saved.referral_captured_at) == (None, None)
    await confirm(v1_client, db)
    assert await db.scalar(select(func.count()).select_from(AffiliateDelivery)) == 0


async def test_a_future_date_counts_as_today(v1_client, db):
    late = int((NOW + timedelta(days=900)).timestamp())
    await sign_up(v1_client, referral_code="A", referral_captured_at=late)
    assert (await account(db)).referral_captured_at == NOW


async def test_nothing_is_saved_or_sent_while_tracking_is_off(
    v1_client, db, session_maker, monkeypatch,
):
    monkeypatch.setattr(get_settings(), "affiliate_tracking_enabled", False)
    await sign_up(v1_client, referral_code="A")
    assert (await account(db)).referral_code is None
    rocket = Rocket()
    assert await deliver(session_maker, rocket) == {"sent": 0, "retry": 0, "failed": 0}
    assert rocket.calls == []


async def test_a_demo_store_can_never_hold_a_code(db):
    store = await merchant(db, slug="demo-salon")
    store.is_demo_store, store.owner_alert_phone = True, None
    await db.flush()
    store.referral_code, store.referral_captured_at = "A", NOW
    with pytest.raises(IntegrityError):
        await db.flush()


# Telling ReferralRocket ---------------------------------------------------------------


async def test_one_sign_up_call_after_the_email_is_confirmed(v1_client, db, session_maker):
    rocket = Rocket()
    await sign_up(v1_client, referral_code="A")
    await deliver(session_maker, rocket)
    assert rocket.calls == []
    await confirm(v1_client, db)
    assert (await deliver(session_maker, rocket))["sent"] == 1
    await deliver(session_maker, rocket, NOW + timedelta(days=1))
    assert rocket.calls == [("addParticipant", {
        "id": "campaign", "email": EMAIL, "referredByCode": "A"})]


async def partner(v1_client, db, session_maker, rocket):
    await sign_up(v1_client, referral_code="A")
    await confirm(v1_client, db)
    await subscribe(db)
    await deliver(session_maker, rocket)
    rocket.calls.clear()


async def test_only_a_captured_payment_makes_one_sale(v1_client, db, session_maker):
    rocket = Rocket()
    await partner(v1_client, db, session_maker, rocket)
    # A mandate check, a start without a payment, a failure and a wrong amount are no sale.
    await razorpay(v1_client, "subscription.authenticated", "e1", "pay_five", amount=500)
    await razorpay(v1_client, "subscription.activated", "e2")
    await razorpay(v1_client, "subscription.pending", "e3", status="failed")
    await razorpay(v1_client, "subscription.charged", "e4", status="failed")
    await razorpay(v1_client, "subscription.charged", "e5", amount=500)
    assert await rows(db, "sale") == []
    later = NOW + timedelta(seconds=9)
    assert await razorpay(v1_client, "subscription.charged", "e6", at=later) == "applied"
    # The same event again, and the same payment in another event.
    assert await razorpay(v1_client, "subscription.charged", "e6", at=later) == "duplicate"
    await razorpay(v1_client, "subscription.charged", "e7", at=later + timedelta(seconds=1))
    assert (await deliver(session_maker, rocket, datetime.now(UTC)))["sent"] == 1
    # The second month is not reported in first_payment mode.
    month = NOW + timedelta(days=30)
    await razorpay(v1_client, "subscription.charged", "e8", "pay_2", at=month)
    await deliver(session_maker, rocket, month + timedelta(hours=1))
    assert rocket.calls == [("qualifyParticipant", {
        "id": "campaign", "email": EMAIL, "amountPaid": "1999.00"})]
    assert await db.scalar(select(func.count()).select_from(BillingPayment)) == 2


async def test_every_payment_mode_reports_each_month_once(
    v1_client, db, session_maker, monkeypatch,
):
    rocket = Rocket()
    await partner(v1_client, db, session_maker, rocket)
    await razorpay(v1_client, "subscription.charged", "e1")
    monkeypatch.setattr(get_settings(), "affiliate_commission_mode", "every_payment")
    for number, payment in ((2, "pay_1"), (3, "pay_2"), (4, "pay_2"), (5, "pay_3")):
        await razorpay(v1_client, "subscription.charged", f"e{number}", payment,
                       at=NOW + timedelta(days=number))
    await deliver(session_maker, rocket, datetime.now(UTC))
    assert [path for path, _ in rocket.calls] == ["qualifyParticipant"] * 3


async def test_a_business_without_a_code_is_never_sent(v1_client, db, session_maker):
    rocket = Rocket()
    await sign_up(v1_client)
    await confirm(v1_client, db)
    await subscribe(db)
    await razorpay(v1_client, "subscription.charged", "e1")
    await deliver(session_maker, rocket)
    assert rocket.calls == [] and await rows(db, "signup") + await rows(db, "sale") == []


async def test_a_sale_that_waits_too_long_is_reported_once(v1_client, db, session_maker):
    await sign_up(v1_client, referral_code="A")
    await subscribe(db)
    await razorpay(v1_client, "subscription.charged", "e1")
    now = datetime.now(UTC)
    held = [await affiliate.sales_held_up(session_maker, now + timedelta(days=days))
            for days in (1, 4, 5)]
    assert held == [0, 1, 0]
    rocket = Rocket()
    await confirm(v1_client, db)
    for days in (5, 6):
        await deliver(session_maker, rocket, now + timedelta(days=days))
    assert [path for path, _ in rocket.calls] == ["addParticipant", "qualifyParticipant"]


async def test_a_sale_waits_for_the_sign_up(v1_client, db, session_maker):
    rocket = Rocket()
    await sign_up(v1_client, referral_code="A")
    await subscribe(db)
    await razorpay(v1_client, "subscription.charged", "e1")
    await deliver(session_maker, rocket)
    assert rocket.calls == []
    await confirm(v1_client, db)
    for minutes in (0, 1):
        await deliver(session_maker, rocket, datetime.now(UTC) + timedelta(minutes=minutes))
    assert [path for path, _ in rocket.calls] == ["addParticipant", "qualifyParticipant"]


@pytest.mark.parametrize("problem", [httpx.ConnectError("down"), 429, 401])
async def test_referralrocket_down_never_blocks_and_is_tried_later(
    v1_client, db, session_maker, problem,
):
    rocket = Rocket(problem, 200, problem, 200)
    await sign_up(v1_client, referral_code="A")
    await confirm(v1_client, db)
    assert (await account(db)).email_verified_at
    assert (await deliver(session_maker, rocket))["retry"] == 1
    assert (await deliver(session_maker, rocket, NOW + timedelta(minutes=5)))["sent"] == 0
    assert (await deliver(session_maker, rocket, NOW + timedelta(minutes=11)))["sent"] == 1
    await subscribe(db)
    assert await razorpay(v1_client, "subscription.charged", "e1") == "applied"
    assert (await account(db)).subscription_status == "active"
    start = datetime.now(UTC)
    assert (await deliver(session_maker, rocket, start))["retry"] == 1
    assert (await deliver(session_maker, rocket, start + timedelta(minutes=11)))["sent"] == 1


async def test_a_lost_answer_is_looked_up_before_a_sale_is_sent_again(
    v1_client, db, session_maker,
):
    rocket = Rocket()
    await partner(v1_client, db, session_maker, rocket)
    await razorpay(v1_client, "subscription.charged", "e1")
    rocket.answers = [httpx.ReadTimeout("slow")]
    start = datetime.now(UTC)
    assert (await deliver(session_maker, rocket, start))["retry"] == 1
    # It does not say whether the sale is there: wait, do not send.
    assert (await deliver(session_maker, rocket, start + timedelta(hours=1)))["retry"] == 1
    assert len(rocket.calls) == 1
    rocket.people = {EMAIL: {"email": EMAIL, "referredByCode": "A", "rewardEventCompleted": True}}
    assert (await deliver(session_maker, rocket, start + timedelta(hours=2)))["sent"] == 1
    assert len(rocket.calls) == 1


async def test_a_lost_sale_that_did_not_arrive_is_sent_again(v1_client, db, session_maker):
    rocket = Rocket()
    await partner(v1_client, db, session_maker, rocket)
    await razorpay(v1_client, "subscription.charged", "e1")
    rocket.answers = [500]
    start = datetime.now(UTC)
    await deliver(session_maker, rocket, start)
    rocket.people = {EMAIL: {"email": EMAIL, "referredByCode": "A", "rewardEventCompleted": False}}
    assert (await deliver(session_maker, rocket, start + timedelta(hours=1)))["sent"] == 1
    assert len(rocket.calls) == 2


async def test_a_refused_call_stops_and_retries_have_an_end(v1_client, db, session_maker):
    await sign_up(v1_client, referral_code="A")
    await confirm(v1_client, db)
    rocket = Rocket(*[429] * 50)
    for day in range(affiliate.MAX_ATTEMPTS + 3):
        await deliver(session_maker, rocket, NOW + timedelta(days=day))
    row = (await rows(db, "signup"))[0]
    assert (len(rocket.calls), row.status, row.error_code) == (12, "failed", "http_429")
    row.status, row.attempts = "queued", 0
    await db.commit()
    rocket = Rocket(400)
    assert (await deliver(session_maker, rocket, NOW + timedelta(days=90)))["failed"] == 1


async def test_own_sign_up_is_marked_and_not_blocked(v1_client, db, session_maker):
    rocket = Rocket(people={EMAIL: {"email": EMAIL.upper(), "referralCode": "A"}})
    await sign_up(v1_client, referral_code="A")
    await confirm(v1_client, db)
    assert (await deliver(session_maker, rocket))["sent"] == 1
    saved = await account(db)
    assert saved.referral_note == "check: own sign-up" and saved.is_active


async def test_logs_hold_no_code_email_or_key(v1_client, db, session_maker, caplog):
    caplog.set_level(logging.INFO)
    await sign_up(v1_client, referral_code="SecretCreator")
    await confirm(v1_client, db)
    await deliver(session_maker, Rocket(500))
    text = "\n".join(record.getMessage() for record in caplog.records)
    for private in ("SecretCreator", EMAIL, "synthetic-key"):
        assert private not in text


# Refunds, numbers and deletion ---------------------------------------------------------


async def test_the_founder_gets_one_email_for_a_refunded_sale(
    v1_client, db, session_maker, monkeypatch,
):
    rocket = Rocket()
    await partner(v1_client, db, session_maker, rocket)
    await razorpay(v1_client, "subscription.charged", "e1")
    await deliver(session_maker, rocket, datetime.now(UTC))
    refund, mail, answers = {"amount_refunded": 0}, [], [False, True]

    async def send(to, _subject, _html, text, **_options):
        mail.append((to, text))
        return answers.pop(0)

    def payment(request):
        assert request.method == "GET" and request.url.path == "/v1/payments/pay_1"
        return httpx.Response(200, json={"id": "pay_1", "status": "captured", **refund})

    monkeypatch.setattr(affiliate, "send_email", send)
    start = datetime.now(UTC)

    async def check(days):
        return await affiliate.check_refunds(
            session_maker, start + timedelta(days=days), httpx.MockTransport(payment))

    assert await check(0) == 0
    refund["amount_refunded"] = 199900
    assert await check(0.5) == 0 and mail == []
    # The email fails once, is tried again, and then stops.
    assert [await check(1), await check(1.1), await check(3)] == [0, 1, 0]
    assert len(mail) == 2 and mail[0][0] == "founder@example.com"
    assert "pay_1" in mail[0][1] and EMAIL not in mail[0][1]


async def test_numbers_are_read_only_and_hold_no_private_data(v1_client, db, session_maker):
    rocket = Rocket()
    await partner(v1_client, db, session_maker, rocket)
    await razorpay(v1_client, "subscription.charged", "e1")
    await sign_up(v1_client, "second@example.com", referral_code="A")
    await sign_up(v1_client, "third@example.com")
    async with session_maker() as session, session.begin():
        found = await numbers(session)
        with pytest.raises(DBAPIError):
            await session.execute(Merchant.__table__.update().values(is_active=False))
    assert len(found) == 1
    assert (found[0]["code"], found[0]["sign_ups"], found[0]["paying_businesses"]) == ("A", 2, 1)
    assert str(found[0]["amount_paid_rs"]) == "1999.00"
    assert EMAIL not in str(found)


async def pay(db, business, *days, status="captured", subscription="sub_one", hour=6):
    """Save one payment on each day. Days are dates, at 06:00 UTC unless told otherwise."""
    for day in days:
        db.add(BillingPayment(
            merchant_id=business.id, razorpay_payment_id="pay_" + uuid4().hex,
            razorpay_subscription_id=subscription, amount_paise=199900, currency="INR",
            status=status, paid_at=datetime.fromisoformat(f"{day}T{hour:02}:00:00+00:00")))
    await db.commit()


async def commission(session_maker):
    async with session_maker() as session, session.begin():
        found = await numbers(session, COMMISSION)
    return {(row["code"], row["month"]): row for row in found}


async def test_commission_is_1000_for_each_of_the_first_six_payments(
    v1_client, db, session_maker,
):
    await sign_up(v1_client, referral_code="A")
    business = await account(db)
    months = [f"2027-{month:02}-05" for month in range(1, 9)]
    await pay(db, business, *months)
    found = await commission(session_maker)
    assert [found["A", day[:7]]["commission_rs"] for day in months] == [1000] * 6 + [0, 0]
    assert [found["A", day[:7]]["payments_after_6"] for day in months] == [0] * 6 + [1, 1]
    assert sum(row["commission_rs"] for row in found.values()) == 6000
    assert EMAIL not in str(found)


async def test_a_new_subscription_continues_the_count(v1_client, db, session_maker):
    await sign_up(v1_client, referral_code="A")
    business = await account(db)
    await pay(db, business, *(f"2027-0{month}-05" for month in range(1, 5)))
    await pay(db, business, *(f"2027-{month}-05" for month in ("09", "10", "11", "12")),
              subscription="sub_two")
    found = await commission(session_maker)
    assert sum(row["commission_rs"] for row in found.values()) == 6000
    assert [found["A", f"2027-{month}"]["commission_rs"]
            for month in ("09", "10", "11", "12")] == [1000, 1000, 0, 0]


async def test_refunded_and_failed_payments_do_not_count(v1_client, db, session_maker):
    await sign_up(v1_client, referral_code="A")
    business = await account(db)
    await pay(db, business, "2027-01-05", "2027-03-05", "2027-04-05", "2027-05-05",
              "2027-06-05", "2027-07-05", "2027-08-05")
    await pay(db, business, "2027-02-05", status="refunded")
    await pay(db, business, "2027-02-06", status="failed")
    found = await commission(session_maker)
    assert (found["A", "2027-02"]["commission_rs"],
            found["A", "2027-02"]["refunded_payments"]) == (0, 1)
    # The seventh month is only the sixth payment that counts.
    assert found["A", "2027-07"]["commission_rs"] == 1000
    assert found["A", "2027-08"]["commission_rs"] == 0


async def test_commission_is_split_by_creator_and_indian_month(v1_client, db, session_maker):
    for email, code in ((EMAIL, "A"), ("two@example.com", "A"), ("three@example.com", "B"),
                        ("four@example.com", None)):
        await sign_up(v1_client, email, **({"referral_code": code} if code else {}))
        await pay(db, await account(db, email), "2027-01-31")
    # 20:00 UTC on 31 January is already 1 February in India.
    await pay(db, await account(db), "2027-01-31", hour=20)
    found = await commission(session_maker)
    assert {key: (row["businesses"], row["commission_rs"]) for key, row in found.items()} == {
        ("A", "2027-01"): (2, 2000), ("A", "2027-02"): (1, 1000), ("B", "2027-01"): (1, 1000)}


async def test_a_refund_of_any_month_is_saved_and_lowers_the_commission(
    v1_client, db, session_maker,
):
    await sign_up(v1_client, referral_code="A")
    await sign_up(v1_client, "other@example.com")
    business, other = await account(db), await account(db, "other@example.com")
    await pay(db, business, "2027-01-05", "2027-02-05")
    await pay(db, other, "2027-02-05")
    second = await db.scalar(select(BillingPayment.razorpay_payment_id).where(
        BillingPayment.merchant_id == business.id).order_by(BillingPayment.paid_at.desc()))
    asked = []

    def payment(request):
        assert request.method == "GET"
        asked.append(name := request.url.path.rsplit("/", 1)[1])
        return httpx.Response(200, json={
            "id": name, "status": "captured", "amount_refunded": 199900 * (name == second)})

    saved = 0
    for step in range(144):
        saved += await affiliate.save_refunds(
            session_maker, NOW + timedelta(minutes=10 * step), httpx.MockTransport(payment))
    # One read a day for each payment of a partner business, none for the other business.
    assert (saved, len(asked), len(set(asked))) == (1, 2, 2)
    found = await commission(session_maker)
    assert [found["A", f"2027-0{month}"]["commission_rs"] for month in (1, 2)] == [1000, 0]


async def test_deleting_a_business_removes_its_partner_data(v1_client, db, session_maker):
    await partner(v1_client, db, session_maker, Rocket())
    await razorpay(v1_client, "subscription.charged", "e1")
    row = await account(db)
    await erase_merchant(db, row, apply=True)
    await db.commit()
    assert await db.scalar(select(func.count()).select_from(AffiliateDelivery)) == 0
    assert (row.referral_code, row.referral_captured_at) == (None, None)
