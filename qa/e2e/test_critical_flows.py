"""PRD §14.1 critical flows that have no test yet. Implement them as features land.

Done: register_verify_onboard (test_registration.py), invite_accept_role_applied
(test_invitations.py), login_logout_lockout (test_login_and_reset.py, test_sessions.py),
add_item_from_scratch (test_items.py),
mark_renewed_history_dashboard_healthy (test_renewal.py),
dashboard_count_click_through (test_item_search.py).
"""

import pytest

pytestmark = pytest.mark.critical

FLOWS = [
    "add_items_from_template",
    "upload_and_download_document",
]


@pytest.mark.parametrize("flow", FLOWS)
def test_flow(flow: str) -> None:
    pytest.skip(f"{flow}: implement when the feature reaches staging")
