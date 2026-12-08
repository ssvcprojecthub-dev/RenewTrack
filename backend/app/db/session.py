"""Engine/session factories and per-request tenant binding."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_settings = get_settings()

# App role: subject to Row-Level Security.
engine = create_engine(_settings.DATABASE_URL, pool_size=_settings.DB_POOL_SIZE, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

# System role: migrations and the reminder planner only. Never used by HTTP handlers.
system_engine = create_engine(_settings.DATABASE_SYSTEM_URL, pool_size=2, pool_pre_ping=True)
SystemSessionLocal = sessionmaker(bind=system_engine, autoflush=False, expire_on_commit=False)


def bind_tenant(session: Session, organization_id: UUID) -> None:
    """Set the RLS tenant for the current transaction (cleared at COMMIT/ROLLBACK)."""
    session.execute(
        text("SELECT set_config('app.current_org', :org, true)"), {"org": str(organization_id)}
    )


@contextmanager
def tenant_session(organization_id: UUID) -> Iterator[Session]:
    """Session bound to one tenant — use in workers that act on behalf of an org."""
    with SessionLocal() as session, session.begin():
        bind_tenant(session, organization_id)
        yield session
