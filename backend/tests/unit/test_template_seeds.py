"""The industry templates themselves (US-10, RT-215)."""

import pytest

from app.domain.recurrence import CycleType
from app.seeds.templates import TEMPLATES


def test_the_industries_of_the_prd():
    assert set(TEMPLATES) == {"clinic", "restaurant", "school"}


@pytest.mark.parametrize("industry", TEMPLATES)
def test_every_suggestion_can_become_an_item(industry):
    spec = TEMPLATES[industry]
    titles = [title.casefold() for title, _, _ in spec["items"]]
    assert titles and len(set(titles)) == len(titles)
    assert spec["name"] and spec["description"]
    for title, category, cycle in spec["items"]:
        assert 2 <= len(title) <= 200 and 2 <= len(category) <= 100
        # A custom cycle would need a number of days, which the seeds cannot give.
        assert CycleType(cycle) is not CycleType.CUSTOM
