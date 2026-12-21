"""Private document storage (ADR-0007): local filesystem for dev/tests, S3-compatible elsewhere."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID

from app.core.config import get_settings

# Magic numbers: validate content, not the file extension (US-13).
_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "application/pdf": (b"%PDF-",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
}
ALLOWED_CONTENT_TYPES = frozenset(_SIGNATURES)


def sniff_content_type(head: bytes) -> str | None:
    """Return the detected allowed MIME type from the first bytes, or None."""
    for ctype, sigs in _SIGNATURES.items():
        if any(head.startswith(s) for s in sigs):
            return ctype
    return None


def build_storage_key(organization_id: UUID, item_id: UUID) -> str:
    """Server-generated, unguessable key. Never derived from user input."""
    return f"org/{organization_id}/items/{item_id}/{uuid.uuid4().hex}"


class Storage(Protocol):
    def presigned_put(self, key: str, content_type: str, max_bytes: int) -> str: ...
    def presigned_get(self, key: str, filename: str) -> str: ...
    def read_head(self, key: str, n: int = 16) -> bytes: ...
    def size(self, key: str) -> int: ...
    def delete(self, key: str) -> None: ...


class LocalStorage:
    """Dev/test adapter. Files under LOCAL_STORAGE_PATH; URLs point at API proxy routes."""

    def __init__(self, root: str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _p(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError("invalid storage key")
        return p

    def presigned_put(self, key: str, content_type: str, max_bytes: int) -> str:
        return f"/api/v1/_local-storage/{key}"

    def presigned_get(self, key: str, filename: str) -> str:
        return f"/api/v1/_local-storage/{key}"

    def write(self, key: str, data: bytes) -> None:
        p = self._p(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def read_head(self, key: str, n: int = 16) -> bytes:
        with self._p(key).open("rb") as f:
            return f.read(n)

    def size(self, key: str) -> int:
        return self._p(key).stat().st_size

    def delete(self, key: str) -> None:
        self._p(key).unlink(missing_ok=True)


class S3Storage:
    def __init__(self) -> None:
        import boto3

        s = get_settings()
        self.bucket = s.S3_BUCKET
        self.ttl = s.PRESIGNED_GET_TTL_SECONDS

        def client(endpoint_url: str | None) -> Any:
            return boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                aws_access_key_id=s.S3_ACCESS_KEY.get_secret_value() if s.S3_ACCESS_KEY else None,
                aws_secret_access_key=(
                    s.S3_SECRET_KEY.get_secret_value() if s.S3_SECRET_KEY else None
                ),
            )

        self.client = client(s.S3_ENDPOINT_URL)
        # The host is part of the signature, so links must be signed for the public address.
        self.link_client = (
            client(s.S3_PUBLIC_ENDPOINT_URL) if s.S3_PUBLIC_ENDPOINT_URL else self.client
        )

    def presigned_put(self, key: str, content_type: str, max_bytes: int) -> str:
        url = self.link_client.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=300,
        )
        if not isinstance(url, str):
            raise TypeError("S3 returned a non-string presigned URL")
        return url

    def presigned_get(self, key: str, filename: str) -> str:
        url = self.link_client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ResponseContentDisposition": f'attachment; filename="{filename}"',
            },
            ExpiresIn=self.ttl,
        )
        if not isinstance(url, str):
            raise TypeError("S3 returned a non-string presigned URL")
        return url

    def read_head(self, key: str, n: int = 16) -> bytes:
        obj = self.client.get_object(Bucket=self.bucket, Key=key, Range=f"bytes=0-{n - 1}")
        head = obj["Body"].read()
        if not isinstance(head, bytes):
            raise TypeError("S3 returned a non-bytes object body")
        return head

    def size(self, key: str) -> int:
        return int(self.client.head_object(Bucket=self.bucket, Key=key)["ContentLength"])

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


def get_storage() -> Storage:
    s = get_settings()
    return S3Storage() if s.STORAGE_BACKEND == "s3" else LocalStorage(s.LOCAL_STORAGE_PATH)
