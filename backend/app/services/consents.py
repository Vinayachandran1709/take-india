"""One consent record for each client and business."""

from sqlalchemy import or_, select, update

from app.models import Booking, Customer, CustomerMessageTask


def message_consent(customer):
    return bool(customer.messages_ok_at and (
        not customer.messages_stopped_at or customer.messages_ok_at > customer.messages_stopped_at
    ))


def offers_consent(customer):
    return bool(customer.offers_opt_in_at and not customer.offers_opt_out_at)


def allow_offers_from_form(customer, now, version):
    """A public form proves no phone, so it cannot undo an earlier stop."""
    if customer.offers_opt_out_at is None:
        customer.offers_opt_in_at = now
        customer.offers_opt_in_version = version


def message_permission():
    return Customer.messages_ok_at.is_not(None) & or_(
        Customer.messages_stopped_at.is_(None),
        Customer.messages_ok_at > Customer.messages_stopped_at,
    )


async def stop_client_messages(db, booking, now):
    await db.execute(update(Customer).where(
        Customer.merchant_id == booking.merchant_id, Customer.id == booking.customer_id,
    ).values(messages_stopped_at=now, offers_opt_out_at=now))
    await db.execute(update(Booking).where(
        Booking.merchant_id == booking.merchant_id, Booking.customer_id == booking.customer_id,
    ).values(whatsapp_consent_at=None))
    visits = select(Booking.id).where(
        Booking.merchant_id == booking.merchant_id, Booking.customer_id == booking.customer_id,
    )
    await db.execute(update(CustomerMessageTask).where(
        CustomerMessageTask.merchant_id == booking.merchant_id,
        CustomerMessageTask.booking_id.in_(visits),
        CustomerMessageTask.status == "PENDING",
    ).values(status="SUPERSEDED", closed_at=now))
