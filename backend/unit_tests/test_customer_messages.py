"""Owner draft copy, private access and the only allowed WhatsApp send callers."""

import ast
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import customer_messages as drafts
from unit_tests.test_manage_booking import FakeDatabase, booking_data, client_for

NOW = datetime(2030, 1, 6, 0, tzinfo=UTC)
WHEN = "Mon, 7 Jan, 10:00 AM"
LINK = "https://typein.co/manage/synthetic"


def data():
    booking = SimpleNamespace(
        booking_date=date(2030, 1, 7), start_time=time(10), is_demo=False,
        total_amount=Decimal("800"), amount_paid=Decimal("0"), amount_to_pay=Decimal("500"),
        advance_status="AWAITING", booking_status="CONFIRMED", refund_due=False,
        hold_expires_at=datetime(2030, 1, 6, 10, 30, tzinfo=UTC),
    )
    merchant = SimpleNamespace(
        business_name="Studio", slug="studio", timezone="Asia/Kolkata",
        maps_url="https://example.test/maps",
    )
    return booking, merchant


@pytest.mark.parametrize(("kind", "body", "end"), [
    ("CONFIRMED", f"Hi Priya, your Gel polish at Studio is confirmed for {WHEN}. "
     "You can pay ₹800 at your visit.", f"View or change your booking: {LINK}"),
    ("MOVED", f"Hi Priya, your Gel polish at Studio has moved to {WHEN}.",
     f"View or change your booking: {LINK}"),
    ("CANCELLED_BY_BUSINESS", f"Hi Priya, sorry, we had to cancel your Gel polish at Studio "
     f"on {WHEN}.", "Book another time: https://typein.co/studio"),
    ("CANCELLED_AS_ASKED", f"Hi Priya, your Gel polish at Studio on {WHEN} is cancelled, "
     "as you asked.", "Book another time: https://typein.co/studio"),
    ("PAYMENT_NOT_RECEIVED",
     "Hi Priya, we could not find your payment of ₹500 for your Gel polish "
     f"at Studio on {WHEN}, so the booking is not confirmed. If you paid, please reply with a "
     "screenshot.", "Book again: https://typein.co/studio"),
    ("REMINDER", f"Hi Priya, a reminder: your Gel polish at Studio is on {WHEN}.",
     f"Directions: https://example.test/maps\n\nView or change your booking: {LINK}"),
    ("PAYMENT_LINK", f"Hi Priya, your Gel polish at Studio on {WHEN} is held for you until "
     f"4:00 PM. Please pay ₹500 to confirm it: {LINK}", ""),
])
def test_exact_message(kind, body, end):
    booking, merchant = data()
    assert drafts.message_text(kind, booking, merchant, "Gel polish", "Priya Example", LINK) == (
        "\n\n".join(part for part in (body, end) if part)
    )
    merchant.business_vertical = "BEAUTY_CLINIC"
    redacted = drafts.message_text(kind, booking, merchant, "Private treatment", "Priya", LINK)
    assert "your visit" in redacted and "Private treatment" not in redacted


def test_optional_copy_uses_paid_refund_policy_and_directions():
    booking, merchant = data()
    booking.is_demo = True
    assert drafts.money_text(booking) == "It is a free trial."
    booking.is_demo = False
    booking.amount_paid = Decimal("500")
    assert drafts.money_text(booking) == "We received ₹500. ₹300 is left to pay at your visit."
    booking.total_amount = Decimal("500")
    assert drafts.money_text(booking) == "We received your full payment of ₹500."
    booking.total_amount = Decimal("0")
    assert drafts.money_text(booking) == ""
    booking.refund_due, booking.advance_status = True, "RECEIVED"
    assert drafts.refund_text(booking, True) == (
        "As per the rule you accepted, the payment is not returned."
    )
    assert drafts.refund_text(booking, False) == "We will return your ₹500."
    booking.advance_status = "CLAIMED"
    assert drafts.refund_text(booking, False) == (
        "We will check your payment and return it if we received it."
    )
    merchant.maps_url = None
    text = drafts.message_text("REMINDER", booking, merchant, "Gel polish", "Priya", LINK)
    assert "\n\nView or change" in text and "Directions:" not in text


@pytest.mark.parametrize("open_review", [False, True])
async def test_private_booking_link_expiry_respects_open_payment_review(open_review):
    token, booking, service, merchant = booking_data()
    booking.refund_due = open_review
    booking.advance_status = "CLAIMED" if open_review else "PAY_AT_VENUE"
    db = FakeDatabase(booking, service, merchant)
    expires = datetime(2030, 1, 14, 5, 30, tzinfo=UTC)
    async with client_for(db, now=expires - timedelta(seconds=1)) as client:
        assert (await client.get(f"/api/v1/manage/{token}")).status_code == 200
    async with client_for(db, now=expires) as client:
        assert (await client.get(f"/api/v1/manage/{token}")).status_code == (
            200 if open_review else 404
        )


def test_only_owner_worker_and_inbound_reply_can_call_whatsapp_transport():
    root = Path(__file__).resolve().parents[1] / "app"
    callers = set()
    forbidden = {"dispatch_booking_message", "send_booking_confirmation",
                 "send_reschedule_confirmation", "send_booking_cancelled",
                 "send_booking_cancelled_by_business"}
    for path in root.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert not any(name in source for name in forbidden), path.name
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                if name in {"_send_template", "send_payload"}:
                    callers.add((path.name, name))
        if "graph.facebook.com" in source:
            assert path.name in {"whatsapp_service.py", "meta_api.py"}
        # typein's own number: only alerts and the redirect reply. An owner's own number: only
        # its connection, its automatic messages and the answer to STOP.
        if "send_message(" in source or "add_task(send_message" in source:
            assert path.name in {
                "whatsapp_account.py", "customer_sends.py", "customer_webhook.py"}
        if path.name in {"whatsapp_account.py", "customer_sends.py", "customer_webhook.py"}:
            assert "whatsapp_api_token" not in source and "whatsapp_service" not in source
    assert callers == {
        ("whatsapp_service.py", "send_payload"),
        ("owner_alerts.py", "_send_template"),
        ("redirect_reply.py", "send_payload"),
    }
