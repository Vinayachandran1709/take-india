"""Tenant records for people, plans, attendance and the owner's money ledger."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.stage_1 import CreatedRecord


class TenantRecord(CreatedRecord):
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("merchants.id", ondelete="RESTRICT")
    )


class Record(TenantRecord):
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def tenant_link(column: str, table: str, name: str, *, ondelete: str = "RESTRICT"):
    return ForeignKeyConstraint(
        [column, "merchant_id"], [f"{table}.id", f"{table}.merchant_id"],
        name=name, ondelete=ondelete,
    )


class Person(Record, Base):
    __tablename__ = "people"
    __table_args__ = (
        tenant_link("customer_id", "customers", "fk_people_customer_tenant"),
        UniqueConstraint("id", "merchant_id", name="uq_people_id_merchant"),
        Index(
            "uq_people_active_name", "customer_id", func.lower(text("name")), unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String(160))
    notes: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class BookingGuest(Record, Base):
    __tablename__ = "booking_guests"
    __table_args__ = (
        tenant_link("booking_id", "bookings", "fk_booking_guests_booking_tenant",
                    ondelete="CASCADE"),
        tenant_link("person_id", "people", "fk_booking_guests_person_tenant", ondelete="CASCADE"),
        CheckConstraint("attendance IN ('PRESENT','ABSENT')", name="attendance"),
        Index("ix_booking_guests_booking_order", "booking_id", "sort_order"),
    )

    booking_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    person_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String(160))
    sort_order: Mapped[int] = mapped_column(Integer)
    attendance: Mapped[str | None] = mapped_column(String(8))


class PlanTerms:
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(8))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    months: Mapped[int | None] = mapped_column(Integer)
    sessions: Mapped[int | None] = mapped_column(Integer)
    valid_days: Mapped[int | None] = mapped_column(Integer)
    no_show_counts: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


def plan_checks():
    return (
        CheckConstraint("price > 0", name="price"),
        CheckConstraint("months IN (1,3,6,12)", name="months"),
        CheckConstraint("sessions BETWEEN 1 AND 200", name="sessions"),
        CheckConstraint("valid_days BETWEEN 1 AND 730", name="valid_days"),
        CheckConstraint(
            "(kind = 'MONTHLY' AND months IS NOT NULL) OR "
            "(kind = 'SESSIONS' AND sessions IS NOT NULL AND valid_days IS NOT NULL)",
            name="terms",
        ),
    )


class PlanOffer(Record, PlanTerms, Base):
    __tablename__ = "plan_offers"
    __table_args__ = (
        UniqueConstraint("id", "merchant_id", name="uq_plan_offers_id_merchant"),
        Index("ix_plan_offers_merchant_order", "merchant_id", "sort_order"),
        *plan_checks(),
    )

    show_on_store: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    sort_order: Mapped[int] = mapped_column(Integer)


class PlanOfferService(Record, Base):
    __tablename__ = "plan_offer_services"
    __table_args__ = (
        tenant_link("plan_offer_id", "plan_offers", "fk_plan_offer_services_offer_tenant"),
        tenant_link("service_id", "services", "fk_plan_offer_services_service_tenant"),
        UniqueConstraint("plan_offer_id", "service_id", name="uq_plan_offer_services_pair"),
    )

    plan_offer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    service_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))


class ClientPlan(Record, PlanTerms, Base):
    __tablename__ = "client_plans"
    __table_args__ = (
        tenant_link("customer_id", "customers", "fk_client_plans_customer_tenant"),
        tenant_link("person_id", "people", "fk_client_plans_person_tenant"),
        tenant_link("plan_offer_id", "plan_offers", "fk_client_plans_offer_tenant"),
        UniqueConstraint("id", "merchant_id", name="uq_client_plans_id_merchant"),
        UniqueConstraint("merchant_id", "request_id", name="uq_client_plans_request"),
        CheckConstraint("status IN ('REQUESTED','ACTIVE','ENDED','DECLINED')", name="status"),
        CheckConstraint("source IN ('STORE','OWNER','IMPORT')", name="source"),
        Index("ix_client_plans_merchant_customer", "merchant_id", "customer_id"),
        *plan_checks(),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    person_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    plan_offer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    sessions_total: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    status: Mapped[str] = mapped_column(String(12))
    starts_on: Mapped[date] = mapped_column(Date)
    paid_till: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(8))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class ClientPlanService(Record, Base):
    __tablename__ = "client_plan_services"
    __table_args__ = (
        tenant_link("client_plan_id", "client_plans", "fk_client_plan_services_plan_tenant"),
        tenant_link("service_id", "services", "fk_client_plan_services_service_tenant"),
        UniqueConstraint("client_plan_id", "service_id", name="uq_client_plan_services_pair"),
    )

    client_plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    service_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))


class PlanBatch(Record, Base):
    __tablename__ = "plan_batches"
    __table_args__ = (
        tenant_link("client_plan_id", "client_plans", "fk_plan_batches_plan_tenant"),
        tenant_link("batch_schedule_id", "batch_schedules", "fk_plan_batches_batch_tenant"),
        CheckConstraint("to_date >= from_date", name="dates"),
        Index("ix_plan_batches_merchant_schedule_date",
              "merchant_id", "batch_schedule_id", "from_date"),
    )

    client_plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    batch_schedule_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    from_date: Mapped[date] = mapped_column(Date)
    to_date: Mapped[date | None] = mapped_column(Date)


class PlanDue(Record, Base):
    __tablename__ = "plan_dues"
    __table_args__ = (
        tenant_link("client_plan_id", "client_plans", "fk_plan_dues_plan_tenant"),
        UniqueConstraint("reference", name="uq_plan_dues_reference"),
        CheckConstraint("status IN ('AWAITING','CLAIMED','RECEIVED','NOT_RECEIVED','EXPIRED')",
                        name="status"),
        Index("ix_plan_dues_merchant_plan_status", "merchant_id", "client_plan_id", "status"),
    )

    client_plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    status: Mapped[str] = mapped_column(String(16))
    reference: Mapped[str] = mapped_column(String(32))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    txn_ref: Mapped[str | None] = mapped_column(String(120))
    upi_id: Mapped[str | None] = mapped_column(String(255))
    payee_name: Mapped[str | None] = mapped_column(String(120))


class ClassMark(Record, Base):
    __tablename__ = "class_marks"
    __table_args__ = (
        tenant_link("client_plan_id", "client_plans", "fk_class_marks_plan_tenant",
                    ondelete="CASCADE"),
        tenant_link("batch_schedule_id", "batch_schedules", "fk_class_marks_batch_tenant",
                    ondelete="CASCADE"),
        UniqueConstraint("id", "merchant_id", name="uq_class_marks_id_merchant"),
        UniqueConstraint("client_plan_id", "batch_schedule_id", "class_date",
                         name="uq_class_marks_plan_batch_date"),
        CheckConstraint("status IN ('PRESENT','ABSENT')", name="status"),
        Index("ix_class_marks_merchant_date", "merchant_id", "class_date"),
    )

    client_plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    batch_schedule_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    class_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(8))
    marked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PlanUse(Record, Base):
    __tablename__ = "plan_uses"
    __table_args__ = (
        tenant_link("client_plan_id", "client_plans", "fk_plan_uses_plan_tenant",
                    ondelete="CASCADE"),
        tenant_link("booking_id", "bookings", "fk_plan_uses_booking_tenant", ondelete="CASCADE"),
        tenant_link("class_mark_id", "class_marks", "fk_plan_uses_mark_tenant", ondelete="CASCADE"),
        UniqueConstraint("booking_id", name="uq_plan_uses_booking"),
        UniqueConstraint("class_mark_id", name="uq_plan_uses_mark"),
        CheckConstraint("sessions <> 0", name="sessions"),
        Index("ix_plan_uses_tenant_plan", "merchant_id", "client_plan_id"),
    )

    client_plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    booking_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    class_mark_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    sessions: Mapped[int] = mapped_column(Integer)
    used_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(120))


class PlanLink(TenantRecord, Base):
    __tablename__ = "plan_links"
    __table_args__ = (
        tenant_link("client_plan_id", "client_plans", "fk_plan_links_plan_tenant",
                    ondelete="CASCADE"),
        Index("ix_plan_links_merchant_plan", "merchant_id", "client_plan_id"),
    )

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    client_plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))


class MoneyEntry(Record, Base):
    __tablename__ = "money_entries"
    __table_args__ = (
        tenant_link("booking_id", "bookings", "fk_money_entries_booking_tenant"),
        tenant_link("client_plan_id", "client_plans", "fk_money_entries_plan_tenant"),
        CheckConstraint("(booking_id IS NULL) <> (client_plan_id IS NULL)", name="one_parent"),
        CheckConstraint("amount <> 0", name="amount"),
        CheckConstraint("method IN ('UPI','CASH','CARD','OTHER')", name="method"),
        CheckConstraint("kind IN ('ADVANCE','VISIT','PLAN','REFUND')", name="kind"),
        Index("ix_money_entries_merchant_date", "merchant_id", "received_on"),
        Index("ix_money_entries_booking", "booking_id"),
        Index("ix_money_entries_plan", "client_plan_id"),
    )

    booking_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    client_plan_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    method: Mapped[str] = mapped_column(String(8))
    kind: Mapped[str] = mapped_column(String(8))
    received_on: Mapped[date] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(200))
    before: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NextVisit(Record, Base):
    __tablename__ = "next_visits"
    __table_args__ = (
        tenant_link("customer_id", "customers", "fk_next_visits_customer_tenant"),
        tenant_link("person_id", "people", "fk_next_visits_person_tenant"),
        tenant_link("service_id", "services", "fk_next_visits_service_tenant"),
        tenant_link("staff_member_id", "staff_members", "fk_next_visits_staff_tenant"),
        tenant_link("from_booking_id", "bookings", "fk_next_visits_from_booking_tenant"),
        tenant_link("booked_booking_id", "bookings", "fk_next_visits_booked_booking_tenant"),
        CheckConstraint("status IN ('WAITING','BOOKED','CLOSED')", name="status"),
        Index("uq_next_visits_waiting", "person_id", "service_id", unique=True,
              postgresql_where=text("status = 'WAITING'")),
        Index("ix_next_visits_merchant_state_date", "merchant_id", "status", "due_on"),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    person_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    service_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    staff_member_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    due_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(8))
    from_booking_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    booked_booking_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ClientMessage(Record, Base):
    __tablename__ = "client_messages"
    __table_args__ = (
        tenant_link("customer_id", "customers", "fk_client_messages_customer_tenant"),
        Index("ix_client_messages_merchant_kind_ref_opened",
              "merchant_id", "kind", "ref_id", "opened_at"),
    )

    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(24))
    ref_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ImportRun(Record, Base):
    __tablename__ = "import_runs"
    __table_args__ = (UniqueConstraint("merchant_id", "request_id", name="uq_import_runs_request"),)

    request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(24))
    rows_created: Mapped[int] = mapped_column(Integer)
    rows_updated: Mapped[int] = mapped_column(Integer)

