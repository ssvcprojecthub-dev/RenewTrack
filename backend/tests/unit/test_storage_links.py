"""Presigned links must use the address the browser can reach."""

from __future__ import annotations

from collections.abc import Iterator
from urllib.parse import parse_qs, urlsplit

import pytest
from botocore.exceptions import ClientError
from botocore.stub import Stubber

from app.core.config import get_settings
from app.integrations.storage import ObjectMissing, S3Storage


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
    assert storage.presigned_get("k", "application/pdf", "inline").startswith(
        "https://files.example.com/"
    )
    assert storage.client.meta.endpoint_url == "http://minio:9000"


def test_links_fall_back_to_the_internal_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("S3_PUBLIC_ENDPOINT_URL", "")
    get_settings.cache_clear()
    link = S3Storage().presigned_get("k", "application/pdf", "inline")
    assert link.startswith("http://minio:9000/")


def query(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


def test_an_upload_link_is_for_one_type_and_size_and_five_minutes() -> None:
    signed = query(S3Storage().presigned_put("k", "application/pdf", 10))
    assert signed["X-Amz-SignedHeaders"] == "content-length;content-type;host"
    assert signed["X-Amz-Expires"] == "300"


def test_a_download_link_fixes_the_type_and_lasts_a_minute() -> None:
    signed = query(S3Storage().presigned_get("k", "image/png", "inline; filename=x"))
    assert signed["X-Amz-Expires"] == "60"
    assert signed["response-content-type"] == "image/png"
    assert signed["response-content-disposition"] == "inline; filename=x"


def test_copying_a_file_that_is_not_there() -> None:
    storage = S3Storage()
    with Stubber(storage.client) as s3:
        s3.add_client_error("copy_object", "NoSuchKey", http_status_code=404)
        with pytest.raises(ObjectMissing):
            storage.copy("a", "b")
        s3.add_client_error("copy_object", "AccessDenied", http_status_code=403)
        with pytest.raises(ClientError):
            storage.copy("a", "b")
