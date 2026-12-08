"""Shared fixtures.

Unit tests (tests/unit) need no services. Integration/API/isolation tests need
PostgreSQL + Redis (docker compose up db redis, or the CI service containers)
and are marked `db`.
"""

import os

os.environ.setdefault("ENVIRONMENT", "ci")
os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production-use-000000")
