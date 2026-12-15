import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { renderPage } from "@/test/render";

import { fetchItem } from "./fetchItems";
import { ItemDetailPage } from "./ItemDetailPage";
import type { Item } from "./types";

vi.mock("./fetchItems", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./fetchItems")>()),
  fetchItem: vi.fn(),
}));
const fetchItemMock = vi.mocked(fetchItem);

const ITEM: Item = {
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
    renderPage(<ItemDetailPage />, at);
    const overview = await screen.findByRole("tab", { name: "Overview" });
    expect(overview).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(overview, { key: "ArrowRight" });
    const history = screen.getByRole("tab", { name: "Renewal history" });
    expect(history).toHaveAttribute("aria-selected", "true");
    expect(history).toHaveFocus();
    expect(screen.getByRole("tabpanel")).toHaveTextContent(/Renewal history isn't available/);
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
