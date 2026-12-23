"""Names and types of uploaded files (US-13, US-14). Pure functions."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import quote

EXTENSIONS: dict[str, tuple[str, ...]] = {
    "application/pdf": (".pdf",),
    "image/png": (".png",),
    "image/jpeg": (".jpg", ".jpeg"),
}
# These change the direction of text, so that "gpj.exe" can be shown as "exe.jpg".
_DIRECTION_MARKS = re.compile("[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def clean_filename(name: str) -> str:
    """The name without folders, control characters and marks that disguise it."""
    name = re.split(r"[/\\]", name)[-1]
    name = "".join(c for c in name if unicodedata.category(c) not in {"Cc", "Cs"})
    return _DIRECTION_MARKS.sub("", name).strip()


def extension_matches(name: str, content_type: str) -> bool:
    stem, dot, extension = name.rpartition(".")
    return bool(stem) and dot + extension.lower() in EXTENSIONS.get(content_type, ())


def content_disposition(name: str, *, inline: bool) -> str:
    """Header value with the name for every browser (RFC 6266)."""
    ascii_name = re.sub(r"[^ !#-$&-\[\]-~]", "_", name)
    kind = "inline" if inline else "attachment"
    return f"{kind}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name, safe='')}"
