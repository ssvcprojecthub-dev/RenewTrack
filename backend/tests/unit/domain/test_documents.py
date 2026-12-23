"""File names and types of uploads (US-13, RT-236)."""

import pytest

from app.domain.documents import clean_filename, content_disposition, extension_matches


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        ("permit.pdf", "permit.pdf"),
        ("  Fire permit (2027).pdf ", "Fire permit (2027).pdf"),
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("C:\\Users\\me\\scan.png", "scan.png"),
        ("a\r\nSet-Cookie: x=1.pdf", "aSet-Cookie: x=1.pdf"),
        ("a\x00b.pdf", "ab.pdf"),
        ("invoice\u202efdp.exe", "invoicefdp.exe"),
        ("bad\ud800.pdf", "bad.pdf"),
        ("अग्नि प्रमाणपत्र.pdf", "अग्नि प्रमाणपत्र.pdf"),
        ("क\u094d\u200dष.pdf", "क\u094d\u200dष.pdf"),  # the joiner belongs to the word
        ("folder/", ""),
    ],
)
def test_clean_filename(given, kept):
    assert clean_filename(given) == kept


@pytest.mark.parametrize(
    ("name", "content_type", "ok"),
    [
        ("a.pdf", "application/pdf", True),
        ("A.PDF", "application/pdf", True),
        ("a.jpg", "image/jpeg", True),
        ("a.jpeg", "image/jpeg", True),
        ("a.exe.png", "image/png", True),  # opens as a picture
        ("a.png.exe", "image/png", False),
        ("a.png", "image/jpeg", False),
        ("pdf", "application/pdf", False),
        (".pdf", "application/pdf", False),
        ("", "application/pdf", False),
        ("a.svg", "image/svg+xml", False),
    ],
)
def test_extension_matches(name, content_type, ok):
    assert extension_matches(name, content_type) is ok


def test_content_disposition():
    assert content_disposition("a b.pdf", inline=False) == (
        "attachment; filename=\"a b.pdf\"; filename*=UTF-8''a%20b.pdf"
    )
    odd = content_disposition('é"; x=\\.pdf', inline=True)
    assert odd == "inline; filename=\"__; x=_.pdf\"; filename*=UTF-8''%C3%A9%22%3B%20x%3D%5C.pdf"
