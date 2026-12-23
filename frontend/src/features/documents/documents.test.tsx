import { fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "@/api/client";
import { renderPage } from "@/test/render";

import type { ItemDocument } from "./api";
import { DocumentsPanel } from "./DocumentsPanel";
import { validateFile } from "./upload";

vi.mock("@/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/api/client")>()),
  api: { GET: vi.fn() },
}));

const DOC: ItemDocument = {
  id: "doc-1",
  item_id: "item-1",
  original_name: "permit.pdf",
  content_type: "application/pdf",
  size_bytes: 2048,
  status: "active",
  uploaded_by: "user-1",
  uploaded_by_name: "Asha",
  created_at: "2027-01-05T10:00:00Z",
};
const LINK = "http://storage.test/file?signature=1";

const answer = (data: unknown) => ({ data, response: new Response() });
const refuse = (status: number, message: string) => ({
  error: { error: { code: "ERROR", message } },
  response: new Response("", { status }),
});

let documents: ItemDocument[];
let link: ReturnType<typeof answer> | ReturnType<typeof refuse>;

beforeEach(() => {
  documents = [DOC];
  link = answer({ url: LINK, expires_in: 60 });
  vi.mocked(api.GET).mockImplementation(((path: string) =>
    Promise.resolve(path.endsWith("/link") ? link : answer(documents))) as never);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const open = (canUpload = true) =>
  renderPage(<DocumentsPanel itemId="item-1" canUpload={canUpload} />, { role: "owner" });
const view = () => screen.findByRole("button", { name: "View permit.pdf in a new tab" });

describe("DocumentsPanel", () => {
  it("lists documents with their size, date and who added them", async () => {
    open();
    expect(await screen.findByText("permit.pdf")).toBeInTheDocument();
    expect(screen.getByText("2 KB · Added 5 Jan 2027 by Asha")).toBeInTheDocument();
  });

  it("lets people without permission to upload only look", async () => {
    documents = [];
    open(false);
    expect(await screen.findByText("No documents yet.")).toBeInTheDocument();
    expect(screen.queryByText("Add documents")).not.toBeInTheDocument();
  });

  it("shows a document in a new tab that cannot reach this one", async () => {
    const tab = { opener: window, location: { href: "" }, close: vi.fn() };
    const openTab = vi.spyOn(window, "open").mockReturnValue(tab as unknown as Window);
    open();
    fireEvent.click(await view());
    expect(openTab).toHaveBeenCalledWith("", "_blank"); // at once, or browsers block it
    await vi.waitFor(() => expect(tab.location.href).toBe(LINK));
    expect(tab.opener).toBeNull();
    expect(api.GET).toHaveBeenCalledWith("/api/v1/documents/{document_id}/link", {
      params: { path: { document_id: "doc-1" }, query: { inline: true } },
    });
  });

  it("closes the tab and says why when there is no link", async () => {
    const tab = { opener: null, location: { href: "" }, close: vi.fn() };
    vi.spyOn(window, "open").mockReturnValue(tab as unknown as Window);
    link = refuse(404, "Document not found");
    open();
    fireEvent.click(await view());
    expect(await screen.findByRole("alert")).toHaveTextContent("Document not found");
    expect(tab.close).toHaveBeenCalled();
  });

  it("explains blocked pop-ups", async () => {
    vi.spyOn(window, "open").mockReturnValue(null);
    open();
    fireEvent.click(await view());
    expect(await screen.findByRole("alert")).toHaveTextContent("Allow pop-ups for this site");
  });

  it("says when a download fails", async () => {
    const storage = vi.fn(() => Promise.resolve(new Response("", { status: 403 })));
    vi.stubGlobal("fetch", storage);
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Download permit.pdf" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be downloaded");
    expect(storage).toHaveBeenCalledWith(LINK);
    expect(screen.getByRole("button", { name: "Download permit.pdf" })).toBeEnabled();
  });
});

describe("validateFile", () => {
  const file = (name: string, type: string, size = 10) => {
    const f = new File(["x"], name, { type });
    Object.defineProperty(f, "size", { value: size });
    return f;
  };
  it.each([
    ["a.pdf", "application/pdf", 10, null],
    ["a.JPG", "image/jpeg", 10, null],
    ["a.pdf.exe", "application/pdf", 10, "Only PDF, JPG and PNG files can be uploaded."],
    ["a.svg", "image/svg+xml", 10, "Only PDF, JPG and PNG files can be uploaded."],
    ["a.pdf", "application/pdf", 0, "This file is empty."],
    ["a.pdf", "application/pdf", 10 * 1024 * 1024, null],
    ["a.pdf", "application/pdf", 10 * 1024 * 1024 + 1, "This file is larger than 10 MB."],
  ])("%s (%s, %i bytes): %s", (name, type, size, message) => {
    expect(validateFile(file(name, type, size))).toBe(message);
  });
});
