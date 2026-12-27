"""Deletion operators exercised only on isolated synthetic database records."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.jobs import data_deletion
from app.models import (
    BillingPayment,
    Booking,
    ClientMessage,
    ClientPlan,
    Customer,
    Merchant,
    MessageLog,
    MoneyEntry,
    NextVisit,
    Person,
    PlanDue,
    PlanLink,
)
from tests.helpers import merchant, monday_hours
from tests.test_booking_engine import booking_payload
from tests.test_stage1_owner_alerts import NOW, fixture
from tests.test_vertical_workflows import v1_client as v1_client

SETTINGS = SimpleNamespace(environment="test")


async def test_customer_dry_run_and_deletion_are_scoped_and_phone_can_book_again(
    v1_client, db, session_maker,
):
    owner, booking = await fixture(db)
    another = await merchant(db, slug="another-deletion-tenant", email="another@example.com")
    customer = await db.get(Customer, booking.customer_id)
    phone = customer.phone_number
    other_customer = Customer(
        merchant_id=another.id, phone_number=phone, full_name="Another tenant's customer",
    )
    db.add_all([other_customer, monday_hours(owner.id)])
    booking.customer_display_name = "Private example"
    booking.payment_txn_ref = "SYNTHETIC123"
    booking.public_token_hash = "a" * 64
    booking.management_token_hash = "b" * 64
    booking.whatsapp_consent_at = NOW
    customer.offers_opt_in_at = NOW
    await db.commit()

    switches = ["--customer", "--merchant-slug", owner.slug, "--phone", phone]
    args = data_deletion.arguments(switches)
    dry = await data_deletion.run_operator(args, SETTINGS, session_maker, NOW)
    assert dry[0] == 0 and dry[1]["mode"] == "dry_run" and dry[1]["bookings"] == 1
    await db.refresh(customer)
    assert customer.phone_number == phone
    with pytest.raises(SystemExit):
        data_deletion.arguments(switches + ["--apply", "--confirm", "wrong-confirmation"])
    args = data_deletion.arguments(switches + ["--apply", "--confirm", owner.slug])
    outcome = await data_deletion.run_operator(args, SETTINGS, session_maker, NOW)
    assert outcome[0] == 0 and outcome[1]["mode"] == "applied"
    await db.refresh(customer)
    await db.refresh(other_customer)
    await db.refresh(booking)
    assert customer.full_name == "Deleted customer" and customer.phone_number.startswith("deleted-")
    assert customer.offers_opt_in_at is None
    assert booking.customer_display_name is None and booking.whatsapp_consent_at is None
    assert booking.public_token_hash is None and booking.management_token_hash is None
    assert booking.payment_txn_ref is None and booking.total_amount == 100
    assert other_customer.phone_number == phone and other_customer.full_name != customer.full_name

    new = await v1_client.post("/api/v1/bookings/initiate", json=booking_payload(
        str(booking.service_id), start_time="11:00", customer_phone=phone,
    ))
    assert new.status_code == 201
    new_customer = await db.scalar(select(Customer).where(
        Customer.merchant_id == owner.id, Customer.phone_number == phone,
    ))
    assert new_customer.id != customer.id


async def test_operator_rolls_back_on_failed_deletion(db, session_maker, monkeypatch):
    owner, booking = await fixture(db)
    customer = await db.get(Customer, booking.customer_id)
    start = customer.phone_number
    real = data_deletion.erase_customer

    async def interrupted(*args, **kwargs):
        await real(*args, **kwargs)
        raise RuntimeError("synthetic interruption")

    monkeypatch.setattr(data_deletion, "erase_customer", interrupted)
    args = data_deletion.arguments([
        "--customer", "--merchant-slug", owner.slug, "--phone", start,
        "--apply", "--confirm", owner.slug,
    ])
    with pytest.raises(RuntimeError, match="synthetic interruption"):
        await data_deletion.run_operator(args, SETTINGS, session_maker, NOW)
    await db.refresh(customer)
    assert customer.phone_number == start
    assert await db.get(Booking, booking.id) is not None


@pytest.mark.parametrize("paid", [False, True])
async def test_merchant_deletion_keeps_only_required_billing_records(db, session_maker, paid):
    owner, booking = await fixture(db)
    other = await merchant(db, slug="preserved-tenant", email="preserved@example.com")
    if paid:
        db.add(BillingPayment(
            merchant_id=owner.id, razorpay_payment_id="synthetic-payment",
            razorpay_subscription_id="synthetic-subscription", amount_paise=199900,
            currency="INR", status="captured", paid_at=NOW,
        ))
    await db.commit()
    slug, owner_id, booking_id, other_id = owner.slug, owner.id, booking.id, other.id
    args = data_deletion.arguments([
        "--merchant", "--merchant-slug", slug, "--apply", "--confirm", slug,
    ])
    code, report = await data_deletion.run_operator(args, SETTINGS, session_maker, NOW)
    assert code == 0 and report["billing_payments_kept"] == int(paid)
    async with session_maker() as read:
        assert await read.get(Booking, booking_id) is None
        assert await read.get(Merchant, other_id) is not None
        archived = await read.get(Merchant, owner_id)
        if paid:
            assert archived is not None and not archived.is_active
            assert archived.slug.startswith("deleted-") and archived.phone_number == ""
            assert (await read.scalar(select(BillingPayment))).amount_paise == 199900
        else:
            assert archived is None

async def test_erasure_removes_stage_two_identifiers_and_preserves_plan_money(db, session_maker):
    owner, booking = await fixture(db)
    customer = await db.get(Customer, booking.customer_id)
    phone = customer.phone_number
    person = Person(merchant_id=owner.id, customer_id=customer.id,
                    name="Synthetic Person", notes="Synthetic private note")
    db.add(person)
    await db.flush()
    date_of_visit = date(2030, 1, 7)
    plan = ClientPlan(merchant_id=owner.id, customer_id=customer.id, person_id=person.id,
                      name="Sample Plan", kind="MONTHLY", months=1, price=Decimal("125.25"),
                      starts_on=date_of_visit, status="ACTIVE", source="OWNER")
    db.add(plan)
    await db.flush()
    due = PlanDue(merchant_id=owner.id, client_plan_id=plan.id,
                  amount=Decimal("125.25"), status="RECEIVED", reference="SYNTHETIC-DUE",
                  txn_ref="SYNTHETIC-TRANSFER")
    payment = MoneyEntry(merchant_id=owner.id, client_plan_id=plan.id, amount=Decimal("125.25"),
                         method="UPI", kind="PLAN", received_on=date_of_visit, note="Private note")
    db.add_all([due, payment, PlanLink(merchant_id=owner.id, client_plan_id=plan.id,
                                     token_hash="e" * 64)])
    db.add_all([
        ClientMessage(merchant_id=owner.id, customer_id=customer.id, kind="PLAN_READY",
                      ref_id=plan.id, opened_at=NOW),
        NextVisit(merchant_id=owner.id, customer_id=customer.id, person_id=person.id,
                  service_id=booking.service_id, due_on=date_of_visit, status="WAITING",
                  from_booking_id=booking.id),
    ])
    await db.flush()
    alert = MessageLog(merchant_id=owner.id, recipient=owner.phone_number,
                       template_name="SYNTHETIC", kind="PLAN_CHECK",
                       dedupe_key=f"plan-check:{due.id}:{plan.id}", payload={"name": person.name})
    db.add(alert)
    await db.commit()
    args = data_deletion.arguments(["--customer","--merchant-slug",owner.slug,"--phone",phone,
                                    "--apply","--confirm",owner.slug])
    code, counts = await data_deletion.run_operator(args, SETTINGS, session_maker, NOW)
    assert code == 0
    for item in ("people", "plan_links", "client_messages", "next_visits", "messages"):
        assert counts[item] == 1
    for obj in (person, plan, payment, due):
        await db.refresh(obj)
    assert person.name == "Deleted person" and person.notes is None and not person.is_active
    assert plan.name == "Sample Plan" and plan.status == "ACTIVE"
    assert payment.amount == Decimal("125.25") and payment.note is None
    assert due.status == "RECEIVED" and due.txn_ref is None
    for model in (PlanLink, ClientMessage, NextVisit, MessageLog):
        assert await db.scalar(select(model).where(model.merchant_id == owner.id)) is None
