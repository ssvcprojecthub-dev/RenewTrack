"""US-13 to US-15: documents, with a real S3-compatible storage."""

import base64
import time
from pathlib import Path

import pytest
from playwright.sync_api import APIRequestContext, FilePayload, Page, expect
from support import Workspace, heading, sign_in

pytestmark = pytest.mark.critical

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def file(name: str, mime: str, data: bytes) -> FilePayload:
    return {"name": name, "mimeType": mime, "buffer": data}


def open_documents(page: Page, title: str) -> None:
    page.get_by_role("link", name=title).first.click()
    expect(heading(page, title)).to_be_visible()
    page.get_by_role("tab", name="Documents").click()


def test_upload_view_and_download(page: Page, workspace: Workspace) -> None:
    clinic = workspace.location("Main Clinic")
    sam = workspace.member("Sam Staff", "staff", clinic)
    workspace.item("Fire permit", clinic, sam)
    sign_in(page, sam)
    page.goto("/items")
    open_documents(page, "Fire permit")
    page.locator("input[type=file]").set_input_files(
        [
            file("Brandschutz für 2027.pdf", "application/pdf", PDF),
            file("photo.png", "image/png", PNG),
            file("renamed.pdf", "application/pdf", b"MZ this is a program"),
            file("notes.txt", "text/plain", b"hello"),
        ]
    )
    documents = page.get_by_role("list", name="Documents")
    expect(documents.get_by_role("listitem")).to_have_count(2)
    expect(documents).to_contain_text("by Sam Staff")
    chosen = page.get_by_role("list", name="Selected files").get_by_role("listitem")
    expect(chosen.filter(has_text="renamed.pdf")).to_contain_text("not what its name says")
    expect(chosen.filter(has_text="notes.txt")).to_contain_text("Only PDF, JPG and PNG")

    with page.expect_download() as download:
        documents.get_by_role("button", name="Download Brandschutz").click()
    assert download.value.suggested_filename == "Brandschutz für 2027.pdf"
    assert Path(download.value.path()).read_bytes() == PDF

    with page.expect_popup() as popup:
        documents.get_by_role("button", name="View photo.png").click()
    popup.value.wait_for_url("http://minio:9000/**")
    expect(popup.value.locator("img")).to_be_visible()

    # Everyone at the location sees them, also after signing in again.
    page.context.clear_cookies()
    sign_in(page, workspace.owner)
    page.goto("/items")
    open_documents(page, "Fire permit")
    expect(documents.get_by_role("listitem")).to_have_count(2)


def test_delete_a_document(page: Page, workspace: Workspace) -> None:
    clinic = workspace.location("Main Clinic")
    workspace.item("Fire permit", clinic, workspace.owner)
    sign_in(page, workspace.owner)
    page.goto("/items")
    open_documents(page, "Fire permit")
    page.locator("input[type=file]").set_input_files(
        [file("old.pdf", "application/pdf", PDF), file("new.pdf", "application/pdf", PDF)]
    )
    documents = page.get_by_role("list", name="Documents").get_by_role("listitem")
    expect(documents).to_have_count(2)
    page.get_by_role("button", name="Delete old.pdf").click()
    question = page.get_by_role("dialog", name="Delete old.pdf?")
    question.get_by_role("button", name="Cancel").click()
    expect(documents).to_have_count(2)
    page.get_by_role("button", name="Delete old.pdf").click()
    question.get_by_role("button", name="Delete").click()
    expect(page.get_by_text("old.pdf was deleted.")).to_be_visible()
    expect(documents).to_have_count(1)
    expect(documents).to_contain_text("new.pdf")
    page.get_by_role("tab", name="Activity").click()
    expect(page.get_by_role("list", name="Activity")).to_contain_text("deleted a document")


def test_what_storage_links_allow(request_context: APIRequestContext, workspace: Workspace) -> None:
    clinic = workspace.location("Main Clinic")
    owner = workspace.owner
    workspace.item("Fire permit", clinic, owner)
    item = workspace.call("GET", "/items", by=owner)["data"][0]["id"]
    started = workspace.call(
        "POST",
        f"/items/{item}/documents",
        by=owner,
        filename="a.pdf",
        content_type="application/pdf",
        size_bytes=len(PDF),
    )

    def put(data: bytes, mime: str = "application/pdf") -> int:
        return request_context.put(
            started["upload_url"], data=data, headers={"Content-Type": mime}
        ).status

    assert put(PDF + b"more") == 403  # not the size that was agreed
    assert put(PDF, "text/html") == 403
    assert put(PDF) == 200
    id_ = started["document_id"]
    workspace.call("POST", f"/documents/{id_}/complete", by=owner)

    link = workspace.call("GET", f"/documents/{id_}/link", by=owner)
    got = request_context.get(link["url"])
    assert got.body() == PDF and got.headers["content-type"] == "application/pdf"
    assert got.headers["content-disposition"].startswith("attachment")
    assert request_context.get(link["url"].split("?")[0]).status == 403  # not public
    longer = link["url"].replace("X-Amz-Expires=5", "X-Amz-Expires=5000")
    assert longer != link["url"] and request_context.get(longer).status == 403
    time.sleep(link["expires_in"] + 1.5)
    assert request_context.get(link["url"]).status == 403
