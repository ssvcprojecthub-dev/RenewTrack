"""Role-based access control matrix (PRD §8.3).

This is the single source of truth for permissions. The API enforces it on
every request; the frontend only uses it to hide controls.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MANAGER = "manager"
    STAFF = "staff"
    VIEWER = "viewer"


class Permission(StrEnum):
    ORG_MANAGE = "org.manage"
    USERS_MANAGE = "users.manage"
    LOCATIONS_MANAGE = "locations.manage"
    ITEMS_READ = "items.read"
    ITEMS_WRITE = "items.write"
    ITEMS_RENEW = "items.renew"
    DOCUMENTS_READ = "documents.read"
    DOCUMENTS_WRITE = "documents.write"
    DOCUMENTS_DELETE = "documents.delete"
    DATA_IMPORT_EXPORT = "data.import_export"
    AUDIT_READ = "audit.read"


class Scope(StrEnum):
    """How far a granted permission reaches."""

    ALL = "all"  # every location in the org
    OWN_LOCATIONS = "own_locations"  # locations assigned to the membership
    OWN_ITEMS = "own_items"  # items where the user is the responsible person


P, S, R = Permission, Scope, Role

MATRIX: dict[Role, dict[Permission, Scope]] = {
    R.OWNER: dict.fromkeys(Permission, S.ALL),
    R.ADMIN: {p: S.ALL for p in Permission if p is not P.ORG_MANAGE},
    R.MANAGER: {
        P.ITEMS_READ: S.OWN_LOCATIONS,
        P.ITEMS_WRITE: S.OWN_LOCATIONS,
        P.ITEMS_RENEW: S.OWN_LOCATIONS,
        P.DOCUMENTS_READ: S.OWN_LOCATIONS,
        P.DOCUMENTS_WRITE: S.OWN_LOCATIONS,
        P.DOCUMENTS_DELETE: S.OWN_LOCATIONS,
        P.DATA_IMPORT_EXPORT: S.OWN_LOCATIONS,
    },
    R.STAFF: {
        P.ITEMS_READ: S.OWN_LOCATIONS,
        P.ITEMS_WRITE: S.OWN_ITEMS,
        P.ITEMS_RENEW: S.OWN_ITEMS,
        P.DOCUMENTS_READ: S.OWN_LOCATIONS,
        P.DOCUMENTS_WRITE: S.OWN_ITEMS,
        P.DOCUMENTS_DELETE: S.OWN_ITEMS,
    },
    R.VIEWER: {
        P.ITEMS_READ: S.OWN_LOCATIONS,
        P.DOCUMENTS_READ: S.OWN_LOCATIONS,
    },
}

ROLE_RANK: dict[Role, int] = {R.VIEWER: 0, R.STAFF: 1, R.MANAGER: 2, R.ADMIN: 3, R.OWNER: 4}


@dataclass(frozen=True, slots=True)
class Actor:
    user_id: UUID
    role: Role
    location_ids: frozenset[UUID]


@dataclass(frozen=True, slots=True)
class ResourceRef:
    """The minimum the checker needs to know about the target resource."""

    location_id: UUID | None = None
    responsible_user_id: UUID | None = None


def scope_for(role: Role, permission: Permission) -> Scope | None:
    return MATRIX[role].get(permission)


def is_allowed(actor: Actor, permission: Permission, resource: ResourceRef | None = None) -> bool:
    """Decide whether ``actor`` may perform ``permission`` on ``resource``.

    With ``resource=None`` this answers "may the actor do this at all"
    (e.g. to create an item in *some* location they manage).
    """
    scope = scope_for(actor.role, permission)
    if scope is None:
        return False
    if scope is Scope.ALL or resource is None:
        return True
    in_location = resource.location_id is not None and resource.location_id in actor.location_ids
    if scope is Scope.OWN_LOCATIONS:
        return in_location
    # OWN_ITEMS: must be the responsible person AND the item must be in one of their locations
    return in_location and resource.responsible_user_id == actor.user_id


def can_look_after(candidate: Actor, location_id: UUID) -> bool:
    """Could they renew an item at this location if they were responsible for it?"""
    item = ResourceRef(location_id=location_id, responsible_user_id=candidate.user_id)
    return is_allowed(candidate, Permission.ITEMS_RENEW, item)


def can_grant_role(granter: Role, target: Role) -> bool:
    """Only owners grant owner; otherwise a user can grant roles below their own."""
    if target is Role.OWNER:
        return granter is Role.OWNER
    return Permission.USERS_MANAGE in MATRIX[granter] and ROLE_RANK[target] < ROLE_RANK[granter]
