"""Render the WhatsApp revision without loading settings or connecting to a database."""

import importlib.util
from io import StringIO
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations


def test_whatsapp_migration_follows_staging_and_owns_only_its_objects() -> None:
    path = (
        Path(__file__).resolve().parents[1]
        / "alembic/versions/c82a6d91e5f0_whatsapp_message_log_and_consent.py"
    )
    spec = importlib.util.spec_from_file_location("whatsapp_migration", path)
    assert spec and spec.loader
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert migration.revision == "c82a6d91e5f0"
    assert migration.down_revision == "a81d7e4c902b"

    def render(operation):
        output = StringIO()
        context = MigrationContext.configure(
            dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output}
        )
        with Operations.context(context):
            operation()
        return output.getvalue()

    upgrade = render(migration.upgrade)
    downgrade = render(migration.downgrade)

    assert "ADD COLUMN whatsapp_consent_at" in upgrade
    assert "CREATE TABLE message_log" in upgrade
    assert "CREATE TABLE whatsapp_webhook_events" in upgrade
    assert "CREATE TABLE meta_inbound_messages" in upgrade
    assert "CREATE TABLE meta_webhook_events" not in upgrade
    assert "DROP TABLE" not in upgrade
    assert "DROP TABLE whatsapp_webhook_events" in downgrade
    assert "DROP TABLE meta_webhook_events" not in downgrade
