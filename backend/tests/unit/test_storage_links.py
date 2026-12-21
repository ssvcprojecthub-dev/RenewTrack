"""Presigned links must use the address the browser can reach."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from app.core.config import get_settings
from app.integrations.storage import S3Storage


@pytest.fixture(autouse=True)
def _s3(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("S3_ENDPOINT_URL", "http://minio:9000")
    monkeypatch.setenv("S3_ACCESS_KEY", "test")
    monkeypatch.setenv("S3_SECRET_KEY", "test")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def test_links_use_the_public_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("S3_PUBLIC_ENDPOINT_URL", "https://files.example.com")
    get_settings.cache_clear()
    storage = S3Storage()
    assert storage.presigned_put("k", "application/pdf", 1).startswith("https://files.example.com/")
    assert storage.presigned_get("k", "a.pdf").startswith("https://files.example.com/")
    assert storage.client.meta.endpoint_url == "http://minio:9000"


def test_links_fall_back_to_the_internal_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("S3_PUBLIC_ENDPOINT_URL", "")
    get_settings.cache_clear()
    assert S3Storage().presigned_get("k", "a.pdf").startswith("http://minio:9000/")
