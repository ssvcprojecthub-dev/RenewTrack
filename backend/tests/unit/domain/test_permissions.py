"""PRD §8.3 RBAC matrix — every role x key permission."""

from uuid import uuid4

import pytest

from app.domain.permissions import (
    Actor,
    Permission,
    ResourceRef,
    Role,
    can_grant_role,
    can_look_after,
    is_allowed,
)

P, R = Permission, Role
LOC_A, LOC_B = uuid4(), uuid4()
ME, OTHER = uuid4(), uuid4()


def actor(role: Role) -> Actor:
    return Actor(user_id=ME, role=role, location_ids=frozenset({LOC_A}))


@pytest.mark.parametrize(
    ("role", "perm", "allowed"),
    [
        (R.OWNER, P.ORG_MANAGE, True),
        (R.ADMIN, P.ORG_MANAGE, False),
        (R.ADMIN, P.USERS_MANAGE, True),
        (R.MANAGER, P.USERS_MANAGE, False),
        (R.MANAGER, P.LOCATIONS_MANAGE, False),
        (R.MANAGER, P.DATA_IMPORT_EXPORT, True),
        (R.STAFF, P.DATA_IMPORT_EXPORT, False),
        (R.ADMIN, P.AUDIT_READ, True),
        (R.MANAGER, P.AUDIT_READ, False),
        (R.VIEWER, P.ITEMS_READ, True),
        (R.VIEWER, P.ITEMS_WRITE, False),
        (R.VIEWER, P.ITEMS_RENEW, False),
    ],
)
def test_role_capabilities(role: Role, perm: Permission, allowed: bool) -> None:
    assert is_allowed(actor(role), perm) is allowed


def test_owner_and_admin_see_all_locations() -> None:
    ref = ResourceRef(location_id=LOC_B, responsible_user_id=OTHER)
    assert is_allowed(actor(R.OWNER), P.ITEMS_WRITE, ref)
    assert is_allowed(actor(R.ADMIN), P.ITEMS_WRITE, ref)


def test_manager_limited_to_own_locations() -> None:
    assert is_allowed(actor(R.MANAGER), P.ITEMS_WRITE, ResourceRef(LOC_A, OTHER))
    assert not is_allowed(actor(R.MANAGER), P.ITEMS_WRITE, ResourceRef(LOC_B, OTHER))


def test_staff_own_items_only() -> None:
    assert is_allowed(actor(R.STAFF), P.ITEMS_RENEW, ResourceRef(LOC_A, ME))
    assert not is_allowed(actor(R.STAFF), P.ITEMS_RENEW, ResourceRef(LOC_A, OTHER))
    assert not is_allowed(actor(R.STAFF), P.ITEMS_RENEW, ResourceRef(LOC_B, ME))
    # but can read everything in own locations
    assert is_allowed(actor(R.STAFF), P.ITEMS_READ, ResourceRef(LOC_A, OTHER))


@pytest.mark.parametrize(
    ("granter", "target", "ok"),
    [
        (R.OWNER, R.OWNER, True),
        (R.OWNER, R.ADMIN, True),
        (R.ADMIN, R.OWNER, False),
        (R.ADMIN, R.ADMIN, False),
        (R.ADMIN, R.MANAGER, True),
        (R.MANAGER, R.STAFF, False),
    ],
)
def test_role_grant_hierarchy(granter: Role, target: Role, ok: bool) -> None:
    assert can_grant_role(granter, target) is ok


@pytest.mark.parametrize(
    ("role", "own_location", "elsewhere"),
    [
        (R.OWNER, True, True),
        (R.ADMIN, True, True),
        (R.MANAGER, True, False),
        (R.STAFF, True, False),
        (R.VIEWER, False, False),
    ],
)
def test_who_can_take_over_items(role, own_location, elsewhere):
    assert can_look_after(actor(role), LOC_A) is own_location
    assert can_look_after(actor(role), LOC_B) is elsewhere
