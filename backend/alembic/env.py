"""Alembic environment. Migrations run as the system DB role (not subject to RLS)."""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import engine_from_config, pool

import app.models  # noqa: F401  (register all tables)
from alembic import context
from app.core.config import get_settings
from app.db.base import Base

sys.path.insert(0, str(Path(__file__).parent))  # lets migrations `from rls import ...`
config = context.config
config.set_main_option("sqlalchemy.url", get_settings().DATABASE_SYSTEM_URL)
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
