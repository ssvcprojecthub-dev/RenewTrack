"""Audit trail writer (US-26). Call inside the same transaction as the change."""

from __future__ import annotations

import ipaddress
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import AuditLog


def _safe_ip(ip: str | None) -> str | None:
    if not ip:
        return None
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        return None
    return ip


def record(
    session: Session,
    *,
    organization_id: UUID,
    actor_user_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: UUID | None,
    changes: dict[str, Any] | None = None,
    ip: str | None = None,
) -> None:
    if changes == {}:
        return  # saved without changing anything
    session.add(
        AuditLog(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            changes=changes,
            ip=_safe_ip(ip),
        )
    )


def diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compact before/after summary containing only changed fields."""
    return {
        k: {"from": before.get(k), "to": after.get(k)}
        for k in sorted(set(before) | set(after))
        if before.get(k) != after.get(k)
    }
