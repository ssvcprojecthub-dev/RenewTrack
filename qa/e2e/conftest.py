"""Shared Playwright fixtures. Test users are created per run with synthetic data only."""

import uuid

import pytest


@pytest.fixture
def unique_email() -> str:
    return f"qa+{uuid.uuid4().hex[:10]}@example.test"
