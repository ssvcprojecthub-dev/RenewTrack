"""PRD §14.1 critical flows. Each test = one flow; implement as features land."""

import pytest

pytestmark = pytest.mark.critical

FLOWS = [
    "register_verify_onboard",
    "login_logout_lockout",
    "add_item_from_scratch_and_template",
    "upload_and_download_document",
    "mark_renewed_history_dashboard_healthy",
    "dashboard_count_click_through",
    "invite_accept_role_applied",
]


@pytest.mark.parametrize("flow", FLOWS)
def test_flow(flow: str) -> None:
    pytest.skip(f"{flow}: implement when the feature reaches staging")
