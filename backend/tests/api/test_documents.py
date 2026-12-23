"""Uploading and opening documents (US-13 to US-15; RT-235 to RT-237, RT-242 to RT-244).

Files are in a folder here. qa/e2e/test_documents.py checks the links against a real storage.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import pytest

from app.core.config import get_settings
from app.db.session import SystemSessionLocal
from app.integrations.storage import LocalStorage
from app.models import Document
from tests.api.test_access_rules import A, _no_throttle, client, loc
from tests.api.test_escalation import person
from tests.api.test_reminder_engine import Org

__all__ = ["_no_throttle"]  # autouse fixture
pytestmark = pytest.mark.db

PDF = b"%PDF-1.7\nHello\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20
JPEG = b"\xff\xd8\xff\xe0" + b"\0" * 20
TYPES = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg"}


@pytest.fixture
def storage(monkeypatch, tmp_path):
    files = LocalStorage(str(tmp_path))
    monkeypatch.setattr("app.services.documents.get_storage", lambda: files)
    return files


@pytest.fixture
def org(storage):
    o = Org()
    o.item_id = o.item()
    return o


def start(headers, item, name="permit.pdf", content_type=None, size=20):
    content_type = content_type or TYPES.get(name.rsplit(".", 1)[-1].lower(), "text/plain")
    return client().post(
        f"{A}/items/{item}/documents",
        headers=headers,
        json={"filename": name, "content_type": content_type, "size_bytes": size},
    )


def finish(headers, id_):
    return client().post(f"{A}/documents/{id_}/complete", headers=headers)


def upload(storage, headers, item, name="permit.pdf", data=PDF, content_type=None):
    started = start(headers, item, name, content_type, len(data))
    assert started.status_code == 201, started.text
    storage.write(started.json()["storage_key"], data)
    return finish(headers, started.json()["document_id"])


def listed(headers, item):
    r = client().get(f"{A}/items/{item}/documents", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def link(headers, id_, **params):
    return client().get(f"{A}/documents/{id_}/link", headers=headers, params=params)


def stored(storage):
    return [p for p in storage.root.rglob("*") if p.is_file()]


def row(id_):
    with SystemSessionLocal() as s:
        return s.get_one(Document, UUID(id_))


def code(response):
    return response.status_code, response.json()["error"]["code"]


# Uploading


@pytest.mark.parametrize(("name", "data"), [("a.pdf", PDF), ("b.PNG", PNG), ("c.jpg", JPEG)])
def test_an_uploaded_file_is_listed_and_kept_as_it_was(org, storage, name, data):
    r = upload(storage, org.h, org.item_id, name, data)
    assert r.status_code == 200, r.text
    doc = r.json()
    assert (doc["original_name"], doc["size_bytes"], doc["status"]) == (name, len(data), "active")
    assert doc["uploaded_by_name"] == "Own Er"
    assert listed(org.h, org.item_id) == [doc]
    (file,) = stored(storage)
    assert file.read_bytes() == data
    assert row(doc["id"]).storage_key.startswith(f"org/{org.id}/items/{org.item_id}/")


def test_several_files_with_the_same_name(org, storage):
    for _ in range(2):
        assert upload(storage, org.h, org.item_id).status_code == 200
    assert len(listed(org.h, org.item_id)) == len(stored(storage)) == 2


def test_nothing_is_listed_or_opened_before_it_was_checked(org, storage):
    started = start(org.h, org.item_id).json()
    storage.write(started["storage_key"], PDF)
    assert listed(org.h, org.item_id) == []
    assert link(org.h, started["document_id"]).status_code == 404


def test_finishing_without_a_file(org):
    id_ = start(org.h, org.item_id).json()["document_id"]
    r = finish(org.h, id_)
    assert code(r) == (422, "VALIDATION_ERROR") and "did not arrive" in r.text
    assert listed(org.h, org.item_id) == []


def test_finishing_twice_changes_nothing(org, storage):
    first = upload(storage, org.h, org.item_id).json()
    again = finish(org.h, first["id"])
    assert (again.status_code, again.json()) == (200, first)
    log = client().get(f"{A}/audit", headers=org.h, params={"item_id": org.item_id}).json()
    assert [e["action"] for e in log["data"]].count("document.uploaded") == 1


# Abuse


@pytest.mark.parametrize(
    ("name", "content_type"),
    [
        ("virus.exe", "application/pdf"),
        ("permit.pdf.exe", "application/pdf"),
        ("page.html", "text/html"),
        ("logo.svg", "image/svg+xml"),
        ("permit.pdf", "text/html"),
        ("photo.png", "image/jpeg"),
        ("permit", "application/pdf"),
        ("../", "application/pdf"),
    ],
)
def test_other_types_are_refused_at_once(org, name, content_type):
    r = start(org.h, org.item_id, name, content_type)
    assert code(r) == (415, "DOCUMENT_TYPE_NOT_ALLOWED")


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("program.pdf", b"MZ\x90\0" + b"\0" * 50),
        ("archive.pdf", b"PK\x03\x04" + b"\0" * 50),
        ("page.png", b"<html><script>alert(1)</script>"),
        ("drawing.png", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
        ("picture.pdf", PNG),
        ("late.pdf", b"<script>alert(1)</script>" + PDF),
        ("tiny.jpg", b"\xff"),
    ],
)
def test_content_that_is_not_what_the_name_says_is_removed(org, storage, name, data):
    assert code(upload(storage, org.h, org.item_id, name, data)) == (
        415,
        "DOCUMENT_TYPE_NOT_ALLOWED",
    )
    assert stored(storage) == [] and listed(org.h, org.item_id) == []


def test_an_empty_file(org, storage):
    assert code(start(org.h, org.item_id, size=0)) == (422, "VALIDATION_ERROR")
    started = start(org.h, org.item_id).json()
    storage.write(started["storage_key"], b"")
    assert finish(org.h, started["document_id"]).status_code == 415


def test_a_file_that_is_also_something_else_is_only_served_as_what_was_checked(org, storage):
    both = PDF + b"<html><script>alert(1)</script></html>PK\x05\x06" + b"\0" * 18
    doc = upload(storage, org.h, org.item_id, data=both).json()
    for inline in (True, False):
        url = link(org.h, doc["id"], inline=inline).json()["url"]
        assert parse_qs(urlsplit(url).query)["type"] == ["application/pdf"]


def test_the_size_limit(org, storage):
    limit = get_settings().MAX_UPLOAD_BYTES
    assert start(org.h, org.item_id, size=limit).status_code == 201
    assert code(start(org.h, org.item_id, size=limit + 1)) == (413, "DOCUMENT_TOO_LARGE")
    # Someone gets more into the storage than they said.
    started = start(org.h, org.item_id).json()
    storage.write(started["storage_key"], PDF + b"\0" * limit)
    assert code(finish(org.h, started["document_id"])) == (413, "DOCUMENT_TOO_LARGE")
    assert stored(storage) == []


def test_a_file_cannot_be_replaced_after_the_check(org, storage):
    started = start(org.h, org.item_id).json()
    storage.write(started["storage_key"], PDF)
    assert finish(org.h, started["document_id"]).status_code == 200
    storage.write(started["storage_key"], b"MZ evil")  # the upload link still works
    finish(org.h, started["document_id"])
    key = row(started["document_id"]).storage_key
    assert (storage.root / key).read_bytes() == PDF
    assert started["storage_key"] not in link(org.h, started["document_id"]).json()["url"]


@pytest.mark.parametrize("name", ["../../../etc/cron.d/x.pdf", "..\\..\\x.pdf", "/x.pdf"])
def test_a_name_with_folders_does_not_choose_where_the_file_goes(org, storage, name):
    doc = upload(storage, org.h, org.item_id, name).json()
    assert doc["original_name"] == "x.pdf"
    (file,) = stored(storage)
    assert "x.pdf" not in str(file) and storage.root in file.parents


# Opening


def test_links_to_save_and_to_look_at_a_file(org, storage):
    doc = upload(storage, org.h, org.item_id, "प्रमाण 1.pdf").json()
    seen = {}
    for inline in (False, True):
        r = link(org.h, doc["id"], inline=inline)
        assert r.status_code == 200 and r.json()["expires_in"] == 60
        seen[inline] = parse_qs(urlsplit(r.json()["url"]).query)["disposition"][0]
    assert seen[False].startswith("attachment; ") and seen[True].startswith("inline; ")
    assert "filename*=UTF-8''%E0%A4%AA" in seen[False]
    r = client().get(f"{A}/documents/{doc['id']}", headers=org.h, follow_redirects=False)
    assert r.status_code == 302 and "attachment" in r.headers["location"]


# Deleting (US-15, RT-250)


def delete(headers, id_):
    return client().delete(f"{A}/documents/{id_}", headers=headers)


def test_a_deleted_document_is_gone_for_everyone(org, storage):
    doc, other = (upload(storage, org.h, org.item_id).json() for _ in range(2))
    assert delete(org.h, doc["id"]).status_code == 204
    assert listed(org.h, org.item_id) == [other]
    assert link(org.h, doc["id"]).status_code == 404
    r = client().get(f"{A}/documents/{doc['id']}", headers=org.h, follow_redirects=False)
    assert r.status_code == 404
    assert finish(org.h, doc["id"]).status_code == 404
    assert len(stored(storage)) == 2  # only hidden: the file is kept


def test_a_deletion_is_recorded_once(org, storage):
    doc = upload(storage, org.h, org.item_id, "old permit.pdf").json()
    assert delete(org.h, doc["id"]).status_code == 204
    assert delete(org.h, doc["id"]).status_code == 404
    deleted = row(doc["id"])
    assert deleted.deleted_at is not None and str(deleted.deleted_by) == org.me
    log = client().get(f"{A}/audit", headers=org.h, params={"item_id": org.item_id}).json()
    (entry,) = [e for e in log["data"] if e["action"] == "document.deleted"]
    assert entry["changes"] == {"name": "old permit.pdf"}


def test_who_may_delete(org, storage):
    manager, staff, viewer = (person(org, r, org.here) for r in ("manager", "staff", "viewer"))
    own = org.item(person=staff.id)
    doc = upload(storage, org.h, org.item_id).json()["id"]
    for who in (staff, viewer):
        assert code(delete(who.h, doc)) == (403, "PERMISSION_DENIED")
    other_location = person(org, "manager", loc(org.h, "East Branch"))
    for who in (other_location, Org()):
        assert delete(who.h, doc).status_code == 404
    assert delete(None, doc).status_code == 401
    assert delete(org.h, uuid4()).status_code == 404
    assert len(listed(org.h, org.item_id)) == 1
    assert delete(manager.h, doc).status_code == 204
    # Staff may, on their own items, also what someone else added.
    assert delete(staff.h, upload(storage, org.h, own).json()["id"]).status_code == 204


# Who may do what


def test_roles(org, storage):
    manager, staff, viewer = (person(org, r, org.here) for r in ("manager", "staff", "viewer"))
    own = org.item(person=staff.id)
    doc = upload(storage, org.h, org.item_id).json()
    for who in (manager, staff, viewer):
        assert listed(who.h, org.item_id) == [doc]
        assert link(who.h, doc["id"]).status_code == 200
    assert upload(storage, manager.h, org.item_id).status_code == 200
    assert upload(storage, staff.h, own).status_code == 200
    for who in (staff, viewer):
        assert code(start(who.h, org.item_id)) == (403, "PERMISSION_DENIED")
        pending = start(org.h, org.item_id).json()["document_id"]
        assert code(finish(who.h, pending)) == (403, "PERMISSION_DENIED")


def test_people_from_elsewhere_find_nothing(org, storage):
    doc = upload(storage, org.h, org.item_id).json()
    pending = start(org.h, org.item_id).json()["document_id"]
    other_location = person(org, "manager", loc(org.h, "East Branch"))
    for who in (other_location, Org()):
        assert link(who.h, doc["id"]).status_code == 404
        assert client().get(f"{A}/documents/{doc['id']}", headers=who.h).status_code == 404
        assert client().get(f"{A}/items/{org.item_id}/documents", headers=who.h).status_code == 404
        assert start(who.h, org.item_id).status_code == 404
        assert finish(who.h, pending).status_code == 404


def test_signing_in_is_needed(org, storage):
    doc = upload(storage, org.h, org.item_id).json()
    assert link(None, doc["id"]).status_code == 401
    assert start(None, org.item_id).status_code == 401
    assert finish(None, doc["id"]).status_code == 401
    assert link(org.h, uuid4()).status_code == 404
