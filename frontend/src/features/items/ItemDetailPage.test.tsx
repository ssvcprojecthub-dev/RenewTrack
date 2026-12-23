import { fireEvent, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { fetchMe } from "@/features/auth/fetchMe";
import { renderPage } from "@/test/render";

import { acknowledgeItem, fetchHistory, fetchItem, fetchNames, setArchived } from "./fetchItems";
import { ItemDetailPage } from "./ItemDetailPage";
import type { ItemDetail } from "./types";

vi.mock("@/features/auth/fetchMe", () => ({ fetchMe: vi.fn() }));
vi.mock("./fetchItems", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./fetchItems")>()),
  fetchItem: vi.fn(),
  fetchHistory: vi.fn(),
  fetchNames: vi.fn(),
  setArchived: vi.fn(),
  acknowledgeItem: vi.fn(),
}));
const fetchItemMock = vi.mocked(fetchItem);

const ITEM: ItemDetail = {
  id: "item-1",
  title: "Fire Safety Certificate",
  location_id: "loc",
  category_id: "cat",
  responsible_user_id: "user",
  expiry_date: "2027-03-31",
  cycle_type: "yearly",
  status: "expired",
  days_until_expiry: -3,
  issuing_authority: "City Fire Department",
  reference_number: "FSC/2026/0042",
  tags: ["safety"],
  archived: false,
};

const at = { path: "/items/item-1", routePath: "/items/:itemId" };

// Braces matter: a function returned from beforeEach is run as a teardown.
beforeEach(() => {
  fetchItemMock.mockReset();
  vi.mocked(fetchMe).mockResolvedValue({
    user_id: "user-1",
    name: "Asha",
    organization_name: "Clinic",
    role: "owner",
    location_ids: ["loc"],
  });
  vi.mocked(fetchHistory).mockReset();
  vi.mocked(setArchived).mockReset();
  vi.mocked(fetchNames).mockResolvedValue({ location: "Main Clinic", responsible: "Asha" });
});

describe("an overdue item", () => {
  const working = "I'm working on it";

  it("can be acknowledged, and then says who works on it", async () => {
    fetchItemMock.mockResolvedValue(ITEM);
    vi.mocked(acknowledgeItem).mockRejectedValueOnce(new Error("The server is busy."));
    renderPage(<ItemDetailPage />, at);
    const button = await screen.findByRole("button", { name: working });
    expect(button).toHaveAccessibleDescription(/this gives you a few more days/);
    fireEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent("Not saved. The server is busy.");
    vi.mocked(acknowledgeItem).mockResolvedValueOnce(undefined);
    fetchItemMock.mockResolvedValue({
      ...ITEM,
      acknowledged_at: "2027-04-02T12:00:00Z",
      acknowledged_by_name: "Asha",
    });
    fireEvent.click(button);
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Asha said on 2 Apr 2027 that they are working on it.",
    );
    expect(screen.queryByRole("button", { name: working })).not.toBeInTheDocument();
  });

  it.each([
    ["the item has not expired", "owner", { status: "expiring_7", days_until_expiry: 3 }],
    ["the user may not renew it", "viewer", {}],
  ] as const)("cannot be acknowledged when %s", async (_, role, changes) => {
    fetchItemMock.mockResolvedValue({ ...ITEM, ...changes });
    renderPage(<ItemDetailPage />, { ...at, role });
    await screen.findByRole("heading", { name: "Next action" });
    expect(screen.queryByRole("button", { name: working })).not.toBeInTheDocument();
  });
});

describe("ItemDetailPage", () => {
  it("shows the item's key information and status in text", async () => {
    fetchItemMock.mockResolvedValue(ITEM);
    renderPage(<ItemDetailPage />, at);

    expect(
      await screen.findByRole("heading", { level: 1, name: "Fire Safety Certificate" }),
    ).toBeInTheDocument();
    expect(fetchItemMock).toHaveBeenCalledWith("item-1", null);
    expect(screen.getByText("City Fire Department · FSC/2026/0042")).toBeInTheDocument();
    expect(screen.getAllByText("Expired").length).toBeGreaterThan(0);
    expect(screen.getByText("31 Mar 2027")).toBeInTheDocument();
    expect(screen.getByText("Annual (12 months)")).toBeInTheDocument();
    expect(screen.getByText(/This item has expired/)).toBeInTheDocument();
  });

  it("offers Renew to roles that can renew, two clicks from the dashboard", async () => {
    fetchItemMock.mockResolvedValue(ITEM);
    renderPage(<ItemDetailPage />, at);
    expect(await screen.findByRole("link", { name: "Renew" })).toHaveAttribute(
      "href",
      "/items/item-1/renew",
    );
    expect(screen.getByRole("link", { name: "Renew now" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Edit" })).toBeInTheDocument();
  });

  it("hides Renew and Edit from viewers", async () => {
    fetchItemMock.mockResolvedValue(ITEM);
    renderPage(<ItemDetailPage />, { ...at, role: "viewer" });
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("link", { name: "Renew" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Renew now" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Edit" })).not.toBeInTheDocument();
  });

  it("switches tabs with the arrow keys", async () => {
    fetchItemMock.mockResolvedValue(ITEM);
    vi.mocked(fetchHistory).mockResolvedValue([
      { id: "c2", expiry_date: "2027-03-31", is_current: true, created_at: "2026-04-01T00:00:00Z" },
      {
        id: "c1",
        expiry_date: "2026-03-31",
        is_current: false,
        renewed_at: "2026-04-01T12:00:00Z",
        renewed_by_name: "Ravi",
        created_at: "2025-04-01T00:00:00Z",
      },
    ]);
    renderPage(<ItemDetailPage />, at);
    const overview = await screen.findByRole("tab", { name: "Overview" });
    expect(overview).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(overview, { key: "ArrowRight" });
    const history = screen.getByRole("tab", { name: "Renewal history" });
    expect(history).toHaveAttribute("aria-selected", "true");
    expect(history).toHaveFocus();
    const list = await screen.findByRole("list", { name: "Renewal history" });
    expect(list).toHaveTextContent(
      /31 Mar 2027.*Current cycle.*31 Mar 2026.*Renewed 1 Apr 2026 by Ravi/,
    );
  });

  it("shows the names behind the item's IDs", async () => {
    fetchItemMock.mockResolvedValue(ITEM);
    renderPage(<ItemDetailPage />, at);
    expect(await screen.findByText("Main Clinic")).toBeInTheDocument();
    expect(screen.getByText("Asha")).toBeInTheDocument();
  });

  it("lets staff change only items they are responsible for", async () => {
    fetchItemMock.mockResolvedValue({ ...ITEM, responsible_user_id: "someone-else" });
    const { unmount } = renderPage(<ItemDetailPage />, { ...at, role: "staff" });
    await screen.findByText("Asha");
    expect(screen.queryByRole("link", { name: "Edit" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Renew" })).not.toBeInTheDocument();
    unmount();

    fetchItemMock.mockResolvedValue({ ...ITEM, responsible_user_id: "user-1" });
    renderPage(<ItemDetailPage />, { ...at, role: "staff" });
    expect(await screen.findByRole("link", { name: "Edit" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Renew" })).toBeInTheDocument();
  });

  it.each([
    ["2028-03-31", "31 Mar 2028 (suggested when you renew)"],
    [null, "You enter it when you renew"],
  ])("shows the next expiry date from the API (%s)", async (date, text) => {
    fetchItemMock.mockResolvedValue({ ...ITEM, suggested_next_expiry: date });
    renderPage(<ItemDetailPage />, at);
    expect(await screen.findByText(text)).toBeInTheDocument();
  });

  it("archives the item only after confirmation", async () => {
    fetchItemMock.mockResolvedValue(ITEM);
    vi.mocked(setArchived).mockResolvedValue();
    renderPage(<ItemDetailPage />, at);
    const archive = await screen.findByRole("button", { name: "Archive" });
    fireEvent.click(archive);
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(setArchived).not.toHaveBeenCalled();

    fireEvent.click(archive);
    const dialog = screen.getByRole("dialog", { name: "Archive Fire Safety Certificate?" });
    fetchItemMock.mockResolvedValue({ ...ITEM, archived: true, status: "archived" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Archive" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Item archived.");
    expect(setArchived).toHaveBeenCalledWith("item-1", true, null);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Unarchive" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Renew" })).not.toBeInTheDocument();
  });

  it("keeps the dialog open when archiving fails", async () => {
    fetchItemMock.mockResolvedValue(ITEM);
    vi.mocked(setArchived).mockRejectedValue(new ApiRequestError("Try again later.", 500, "X"));
    renderPage(<ItemDetailPage />, at);
    fireEvent.click(await screen.findByRole("button", { name: "Archive" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Archive" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Try again later.");
  });

  it("unarchives at once, and says why when the plan is full", async () => {
    fetchItemMock.mockResolvedValue({ ...ITEM, archived: true, status: "archived" });
    vi.mocked(setArchived).mockRejectedValueOnce(
      new ApiRequestError("Your plan allows 10 items.", 409, "PLAN_LIMIT_ITEMS"),
    );
    renderPage(<ItemDetailPage />, at);
    fireEvent.click(await screen.findByRole("button", { name: "Unarchive" }));
    expect(await screen.findByText(/Your plan allows 10 items/)).toBeInTheDocument();
    vi.mocked(setArchived).mockResolvedValue();
    fireEvent.click(screen.getByRole("button", { name: "Unarchive" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Item unarchived.");
    expect(setArchived).toHaveBeenLastCalledWith("item-1", false, null);
  });

  it("names documents that did not upload during a renewal", async () => {
    fetchItemMock.mockResolvedValue(ITEM);
    renderPage(<ItemDetailPage />, {
      ...at,
      path: {
        pathname: "/items/item-1",
        state: { renewedTo: "2028-03-31", failedUploads: ["a.pdf"] },
      },
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("Not uploaded: a.pdf");
  });

  it.each([
    ["owner", true],
    ["admin", true],
    ["manager", false],
    ["viewer", false],
  ] as const)("shows the activity tab only to people who may read it (%s)", async (role, seen) => {
    fetchItemMock.mockResolvedValue(ITEM);
    renderPage(<ItemDetailPage />, { ...at, role });
    await screen.findByRole("tab", { name: "Documents" });
    expect(screen.queryAllByRole("tab", { name: "Activity" })).toHaveLength(seen ? 1 : 0);
  });

  it("confirms an item that was just added", async () => {
    fetchItemMock.mockResolvedValue(ITEM);
    renderPage(<ItemDetailPage />, {
      ...at,
      path: { pathname: "/items/item-1", state: { created: true } },
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Item added");
  });

  it("confirms a renewal that just happened", async () => {
    fetchItemMock.mockResolvedValue({ ...ITEM, expiry_date: "2028-03-31", status: "healthy" });
    renderPage(<ItemDetailPage />, {
      ...at,
      path: { pathname: "/items/item-1", state: { renewedTo: "2028-03-31" } },
    });
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Renewed. The new expiry date is 31 Mar 2028.",
    );
  });

  it("shows a not-found page for a missing or other-tenant item", async () => {
    fetchItemMock.mockRejectedValue(new ApiRequestError("Not found", 404, "NOT_FOUND"));
    renderPage(<ItemDetailPage />, at);
    expect(
      await screen.findByRole("heading", { level: 1, name: "Item not found" }),
    ).toBeInTheDocument();
  });
});
