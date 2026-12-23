"""US-26: every action that is written can be found through a filter (RT-321)."""

import re
from pathlib import Path

import pytest

import app
from app.domain.audit import AREAS, AuditArea, area_of
from app.services.audit import diff, record

SOURCE = Path(app.__file__).parent
ACTIONS = {
    action
    for file in SOURCE.rglob("*.py")
    for action in re.findall(r'action="([^"]+)"', file.read_text(encoding="utf-8"))
}


def test_every_action_belongs_to_an_area():
    assert len(ACTIONS) > 20
    assert {a for a in ACTIONS if area_of(a) is None} == set()


def test_the_web_app_has_words_for_every_action():
    words = SOURCE.parents[1] / "frontend/src/features/audit/describe.ts"
    if not words.exists():
        pytest.skip("only the backend is here")
    text = words.read_text(encoding="utf-8")
    assert {a for a in ACTIONS if f'"{a}"' not in text} == set()


def test_areas():
    assert set(AREAS) == set(AuditArea)
    assert area_of("item.renewed") is AuditArea.ITEMS
    assert area_of("invite.created") is AuditArea.TEAM
    assert area_of("unknown.thing") is None


def test_diff_has_only_what_changed():
    before, after = {"a": 1, "b": 2, "gone": 3}, {"a": 1, "b": 5, "new": None}
    assert diff(before, after) == {"b": {"from": 2, "to": 5}, "gone": {"from": 3, "to": None}}
    assert diff(before, before) == {}


class Session:
    def __init__(self) -> None:
        self.added: list = []

    def add(self, row) -> None:
        self.added.append(row)


@pytest.mark.parametrize(("changes", "entries"), [({}, 0), (None, 1), ({"a": 1}, 1)])
def test_saving_without_changes_is_not_recorded(changes, entries):
    session = Session()
    record(
        session,  # type: ignore[arg-type]
        organization_id=None,  # type: ignore[arg-type]
        actor_user_id=None,
        action="org.updated",
        entity_type="organization",
        entity_id=None,
        changes=changes,
    )
    assert len(session.added) == entries


@pytest.mark.parametrize(
    ("ip", "kept"), [("203.0.113.7", "203.0.113.7"), ("testclient", None), (None, None)]
)
def test_only_a_real_address_is_kept(ip, kept):
    session = Session()
    record(
        session,  # type: ignore[arg-type]
        organization_id=None,  # type: ignore[arg-type]
        actor_user_id=None,
        action="auth.login",
        entity_type="user",
        entity_id=None,
        ip=ip,
    )
    assert session.added[0].ip == kept
