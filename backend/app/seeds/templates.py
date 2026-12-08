"""Industry template seed data (PRD §8.4). Idempotent: run with `python -m app.seeds.templates`.

These lists are starting points only. Requirements differ by region and sector;
the product tracks dates and documents and does not provide legal advice.
"""

from __future__ import annotations

from typing import TypedDict

from sqlalchemy import select


class _TemplateSpec(TypedDict):
    name: str
    items: list[tuple[str, str, str]]


TEMPLATES: dict[str, _TemplateSpec] = {
    "clinic": {
        "name": "Clinic / Diagnostic lab",
        "items": [
            ("Clinical establishment registration", "Registration", "yearly"),
            ("Fire safety certificate", "Safety", "yearly"),
            ("Biomedical waste authorization", "Environmental", "yearly"),
            ("Pollution control consent", "Environmental", "yearly"),
            ("Doctor registration renewal", "Professional registration", "yearly"),
            ("Equipment calibration", "Equipment", "yearly"),
            ("Professional indemnity insurance", "Insurance", "yearly"),
        ],
    },
    "restaurant": {
        "name": "Restaurant / Cafe",
        "items": [
            ("Food safety license", "License", "yearly"),
            ("Trade license", "License", "yearly"),
            ("Fire safety certificate", "Safety", "yearly"),
            ("Health and labor registrations", "Registration", "yearly"),
            ("Pest control contract", "Contract", "quarterly"),
            ("Gas safety inspection", "Safety", "yearly"),
            ("Business insurance", "Insurance", "yearly"),
        ],
    },
    "school": {
        "name": "School / Coaching center",
        "items": [
            ("Fire safety certificate", "Safety", "yearly"),
            ("Building safety certificate", "Safety", "yearly"),
            ("Affiliation / recognition renewal", "Registration", "yearly"),
            ("Transport vehicle fitness certificate", "Transport", "yearly"),
            ("Transport vehicle permit", "Transport", "yearly"),
            ("Staff background-check renewals", "HR", "yearly"),
            ("Institution insurance", "Insurance", "yearly"),
        ],
    },
}


def seed() -> None:
    from app.db.session import SystemSessionLocal
    from app.models import ItemTemplate, TemplateItem

    with SystemSessionLocal() as session, session.begin():
        for industry, spec in TEMPLATES.items():
            tpl = session.scalars(
                select(ItemTemplate).where(ItemTemplate.industry == industry)
            ).first()
            if tpl is None:
                tpl = ItemTemplate(industry=industry, name=spec["name"])
                session.add(tpl)
                session.flush()
            existing = {t.title for t in tpl.items}
            for title, category, cycle in spec["items"]:
                if title not in existing:
                    session.add(
                        TemplateItem(
                            template_id=tpl.id, title=title, category=category, default_cycle=cycle
                        )
                    )


if __name__ == "__main__":
    seed()
