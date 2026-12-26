"""Compare Stage 1 ORM fields with the guarded PostgreSQL schema."""

import re

from sqlalchemy import CheckConstraint, inspect

from app.models.base import Base

FIELDS = {
    "merchants": "upi_button_enabled advance_rule advance_refund_hours slot_interval_minutes "
    "min_notice_minutes buffer_minutes booking_window_days email_verified_at alert_phone_verified",
    "services": "payment_mode",
    "bookings": "buffer_minutes advance_rule advance_refund_hours cancelled_at "
    "consent_text_version",
    "customers": "offers_opt_in_at offers_opt_in_version offers_opt_out_at",
    "message_log": "kind dedupe_key payload next_attempt_at locked_until email_sent_at",
    "customer_message_tasks": None,
    "media_assets": None,
    "merchant_faqs": None,
    "merchant_slug_aliases": None,
    "contact_checks": None,
}


def normalized_default(value):
    return re.sub(r"::[a-z ]+$", "", str(value).strip().lower()).strip("'()")


def compare_schema(connection):
    inspector = inspect(connection)
    for name, fields in FIELDS.items():
        table = Base.metadata.tables[name]
        actual = {item["name"]: item for item in inspector.get_columns(name)}
        for field in fields.split() if fields else table.columns.keys():
            column = table.c[field]
            reflected = actual[field]
            dialect = connection.dialect
            expected_type = column.type.compile(dialect=dialect)
            assert expected_type == reflected["type"].compile(dialect=dialect)
            assert column.nullable == reflected["nullable"]
            default = column.server_default
            assert normalized_default(default.arg if default else None) == normalized_default(
                reflected["default"]
            )
        checks = {item["name"] for item in inspector.get_check_constraints(name)}
        for item in table.constraints:
            if isinstance(item, CheckConstraint):
                if not fields or str(item.name).split(f"ck_{name}_")[-1] in fields.split():
                    assert item.name in checks, (name, item.name)
        indices = {item["name"]: item for item in inspector.get_indexes(name)}
        for item in table.indexes:
            names = [column.name for column in item.columns]
            if not fields or set(names) & set(fields.split()):
                assert indices[item.name]["column_names"] == names
                assert bool(indices[item.name]["unique"]) == bool(item.unique)
    assert "ck_bookings_buffer_minutes" in {
        item["name"] for item in inspector.get_check_constraints("bookings")
    }
    assert "ck_batch_schedules_buffer_minutes" not in {
        item["name"] for item in inspector.get_check_constraints("batch_schedules")
    }


async def test_stage1_metadata_matches_migrated_schema(test_engine):
    async with test_engine.connect() as connection:
        await connection.run_sync(compare_schema)
