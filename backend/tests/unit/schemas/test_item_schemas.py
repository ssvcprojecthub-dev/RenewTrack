"""What the item form may send (US-06, RT-186)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.items import ItemCreate, ItemUpdate

VALID = {
    "title": "Fire Safety Certificate",
    "category_id": uuid4(),
    "location_id": uuid4(),
    "responsible_user_id": uuid4(),
    "expiry_date": "2027-03-31",
}
LIMITS = [
    ("title", "x"),
    ("title", "x" * 201),
    ("issuing_authority", "x" * 201),
    ("reference_number", "x" * 101),
    ("notes", "x" * 5001),
    ("cost", "-1"),
    ("cost", "1.234"),
    ("cost", "10000000000"),
    ("cycle_custom_days", 0),
    ("cycle_custom_days", 3651),
    ("cycle_type", "half_yearly"),
    ("tags", ["x" * 51]),
    ("tags", [" "]),
    ("tags", ["x"] * 21),
    ("status", "healthy"),  # calculated, never sent
]


def test_only_five_fields_are_required():
    item = ItemCreate(**{**VALID, "title": "  Fire Safety Certificate "})
    assert item.title == "Fire Safety Certificate"
    assert (item.issue_date, item.cycle_type, item.tags) == (None, "none", [])


@pytest.mark.parametrize("field", VALID)
def test_required_fields(field):
    with pytest.raises(ValidationError, match=field):
        ItemCreate(**{k: v for k, v in VALID.items() if k != field})


@pytest.mark.parametrize(("field", "value"), LIMITS)
def test_creating_and_editing_have_the_same_limits(field, value):
    with pytest.raises(ValidationError):
        ItemCreate(**VALID, **{field: value}) if field != "title" else ItemCreate(
            **{**VALID, field: value}
        )
    with pytest.raises(ValidationError):
        ItemUpdate(**{field: value})


@pytest.mark.parametrize("issued", ["2027-03-31", "2027-04-01"])
def test_the_issue_date_is_before_the_expiry_date(issued):
    with pytest.raises(ValidationError, match="earlier than expiry_date"):
        ItemCreate(**VALID, issue_date=issued)
    assert ItemCreate(**VALID, issue_date="2027-03-30").issue_date


def test_a_custom_cycle_needs_its_days():
    with pytest.raises(ValidationError, match="cycle_custom_days is required"):
        ItemCreate(**VALID, cycle_type="custom")
    assert ItemCreate(**VALID, cycle_type="custom", cycle_custom_days=45).cycle_custom_days == 45
