"""What the audit log can be narrowed down to (US-26)."""

from __future__ import annotations

from enum import StrEnum


class AuditArea(StrEnum):
    ITEMS = "items"
    DOCUMENTS = "documents"
    SIGN_IN = "sign_in"
    TEAM = "team"
    LOCATIONS = "locations"
    SETTINGS = "settings"


# Every action belongs to one area, by how its name starts.
AREAS: dict[AuditArea, tuple[str, ...]] = {
    AuditArea.ITEMS: ("item.", "items.", "template."),
    AuditArea.DOCUMENTS: ("document.",),
    AuditArea.SIGN_IN: ("auth.",),
    AuditArea.TEAM: ("member.", "invite."),
    AuditArea.LOCATIONS: ("location.",),
    AuditArea.SETTINGS: ("org.", "settings."),
}


def area_of(action: str) -> AuditArea | None:
    return next((area for area, starts in AREAS.items() if action.startswith(starts)), None)
