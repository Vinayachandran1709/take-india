import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

def migration_url() -> tuple[str, dict[str, object]]:
    from app.core.config import get_settings
    from app.core.database import normalize_database_url
    from app.core.test_safety import assert_test_database_safe

    settings = get_settings()
    raw_url = (
        assert_test_database_safe(settings)
        if settings.environment == "test"
        else settings.direct_database_url
    )
    if not raw_url:
        raise RuntimeError("DIRECT_DATABASE_URL is required for Alembic")
    return normalize_database_url(raw_url)


def run_migrations_offline() -> None:
    # PostgreSQL SQL rendering needs no application settings, .env file, or connection.
    from app.models import Base

    context.configure(
        dialect_name="postgresql",
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: object) -> None:
    from app.models import Base

    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    url, connect_args = migration_url()
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = url
    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
