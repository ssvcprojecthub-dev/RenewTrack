"""An organization with 5,000 items, to measure speed with (PRD §9.1, RT-261).

    docker compose run --rm -e LOAD_EMAIL=... -e LOAD_PASSWORD=... api python -m app.seeds.load_test

Then sign in with that address, or run ``make load``. Synthetic data only, never in staging or
the pilot. Running it again with the same address adds nothing.
"""

from __future__ import annotations

import os
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from app.core.clock import Clock, system_clock
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SystemSessionLocal
from app.models import Category, ComplianceItem, ItemCycle, Location, Membership, Organization, User

ITEMS = 5_000
KINDS = ("Fire safety", "Insurance", "Trade licence", "Lift inspection", "Vendor contract")
ZONES = ("UTC", "Asia/Kolkata", "America/New_York", "Pacific/Auckland")


def add_items(
    session: Session,
    organization_id: UUID,
    user_id: UUID,
    count: int = ITEMS,
    clock: Clock = system_clock,
) -> None:
    """Items at 20 locations, expiring from 100 days ago to 400 days ahead. Some are archived."""
    now = clock.now_utc()
    places = [
        Location(organization_id=organization_id, name=f"Branch {n:02}", timezone=ZONES[n % 4])
        for n in range(20)
    ]
    kinds = [Category(organization_id=organization_id, name=name) for name in KINDS]
    session.add_all([*places, *kinds])
    session.flush()
    items = []
    cycles = []
    for n in range(count):
        item_id, expiry = uuid4(), now.date() + timedelta(days=n * 7 % 500 - 100)
        items.append(
            {
                "id": item_id,
                "organization_id": organization_id,
                "location_id": places[n % 20].id,
                "category_id": kinds[n % 5].id,
                "responsible_user_id": user_id,
                "title": f"{KINDS[n % 5]} certificate {n:05}",
                "reference_number": f"REF/{n:05}",
                "issuing_authority": "City Council",
                "cycle_type": "yearly",
                "current_expiry_date": expiry,
                "tags": [],
                "archived_at": now if n % 25 == 0 else None,
            }
        )
        cycles.append(
            {
                "id": uuid4(),
                "organization_id": organization_id,
                "item_id": item_id,
                "expiry_date": expiry,
                "is_current": True,
            }
        )
    session.execute(insert(ComplianceItem), items)
    session.execute(insert(ItemCycle), cycles)
    session.execute(
        update(ComplianceItem)
        .where(
            ComplianceItem.organization_id == organization_id,
            ComplianceItem.id == ItemCycle.item_id,
            ComplianceItem.current_cycle_id.is_(None),
        )
        .values(current_cycle_id=ItemCycle.id)
        .execution_options(synchronize_session=False)
    )


def seed(email: str, password: str) -> None:
    if get_settings().is_production_like:
        raise SystemExit("Never put load-test data in staging or the pilot.")
    with SystemSessionLocal() as session, session.begin():
        if session.scalar(select(User.id).where(User.email == email)):
            print("This address already has an account, so nothing was added.")
            return
        org = Organization(name="Load test", default_timezone="UTC", plan="pro")
        user = User(
            email=email,
            name="Load Test",
            password_hash=hash_password(password),
            status="active",
            email_verified_at=system_clock.now_utc(),
        )
        session.add_all([org, user])
        session.flush()
        session.add(
            Membership(organization_id=org.id, user_id=user.id, role="owner", status="active")
        )
        add_items(session, org.id, user.id)
        print(f"Added {ITEMS} items for {email}.")


if __name__ == "__main__":
    seed(os.environ["LOAD_EMAIL"].strip().lower(), os.environ["LOAD_PASSWORD"])
