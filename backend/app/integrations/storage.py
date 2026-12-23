"""Private document storage (ADR-0007): local filesystem for dev/tests, S3-compatible elsewhere."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlencode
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


class ObjectMissing(Exception):
    """There is no file under this key."""


def build_upload_key(organization_id: UUID) -> str:
    """Where a browser puts a file before it is checked. A bucket rule may empty uploads/."""
    return f"uploads/{organization_id}/{uuid.uuid4().hex}"


def build_storage_key(organization_id: UUID, item_id: UUID) -> str:
    """Server-generated, unguessable key. Never derived from user input."""
    return f"org/{organization_id}/items/{item_id}/{uuid.uuid4().hex}"


class Storage(Protocol):
    def presigned_put(self, key: str, content_type: str, size_bytes: int) -> str: ...
    def presigned_get(self, key: str, content_type: str, disposition: str) -> str: ...
    def copy(self, source: str, target: str) -> None: ...
    def read_head(self, key: str, n: int = 16) -> bytes: ...
    def size(self, key: str) -> int: ...
    def delete(self, key: str) -> None: ...


class LocalStorage:
    """For tests only: files in a folder. Nothing serves its links; use MinIO to run the app."""

    def __init__(self, root: str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _p(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError("invalid storage key")
        return p

    def presigned_put(self, key: str, content_type: str, size_bytes: int) -> str:
        return f"http://storage.test/{key}"

    def presigned_get(self, key: str, content_type: str, disposition: str) -> str:
        query = urlencode({"type": content_type, "disposition": disposition})
        return f"http://storage.test/{key}?{query}"

    def copy(self, source: str, target: str) -> None:
        if not self._p(source).is_file():
            raise ObjectMissing(source)
        self._p(target).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self._p(source), self._p(target))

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
        from botocore.config import Config

        s = get_settings()
        self.bucket = s.S3_BUCKET
        self.ttl = s.PRESIGNED_GET_TTL_SECONDS

        def client(endpoint_url: str | None) -> Any:
            return boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                region_name=s.S3_REGION,
                config=Config(signature_version="s3v4"),  # older ones do not sign the size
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

    def presigned_put(self, key: str, content_type: str, size_bytes: int) -> str:
        """Accepts only a file of exactly this type and size."""
        url = self.link_client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ContentType": content_type,
                "ContentLength": size_bytes,
            },
            ExpiresIn=300,
        )
        if not isinstance(url, str):
            raise TypeError("S3 returned a non-string presigned URL")
        return url

    def presigned_get(self, key: str, content_type: str, disposition: str) -> str:
        url = self.link_client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ResponseContentType": content_type,
                "ResponseContentDisposition": disposition,
            },
            ExpiresIn=self.ttl,
        )
        if not isinstance(url, str):
            raise TypeError("S3 returned a non-string presigned URL")
        return url

    def copy(self, source: str, target: str) -> None:
        from botocore.exceptions import ClientError

        try:
            self.client.copy_object(
                Bucket=self.bucket, Key=target, CopySource={"Bucket": self.bucket, "Key": source}
            )
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in {"NoSuchKey", "404"}:
                raise ObjectMissing(source) from e
            raise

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
