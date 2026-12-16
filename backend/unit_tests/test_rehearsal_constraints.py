"""Check SQL rendering only. No migration or connection is executed."""

import importlib.util
import io
import re
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.models import Base
from scripts.rehearsal_probe import MESSAGE_CONSTRAINTS


def test_probe_constraint_names_match_online_metadata_convention():
    path = Path(__file__).resolve().parents[1] / (
        "alembic/versions/c82a6d91e5f0_whatsapp_message_log_and_consent.py"
    )
    spec = importlib.util.spec_from_file_location("whatsapp_revision_for_rendering", path)
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    output = io.StringIO()
    context = MigrationContext.configure(dialect_name="postgresql", opts={
        "as_sql": True, "output_buffer": output, "target_metadata": Base.metadata,
    })
    with Operations.context(context):
        revision.upgrade()
    rendered_names = set(re.findall(r"CONSTRAINT (\w+)\b", output.getvalue()))
    assert MESSAGE_CONSTRAINTS <= rendered_names
    preview = path.parents[3] / "docs/migrations/c82a6d91e5f0_whatsapp_preview.sql"
    rendered = re.sub(r"\s+", " ", output.getvalue()).strip()
    stored = re.sub(r"\s+", " ", preview.read_text(encoding="utf-8")).strip()
    assert rendered in stored
