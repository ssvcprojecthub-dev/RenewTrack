import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderPage } from "@/test/render";

import { fetchItems } from "./fetchItems";
import { itemsListHref, parseItemFilters } from "./filters";
import { ItemsListPage } from "./ItemsListPage";

vi.mock("./fetchItems", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./fetchItems")>()),
  fetchItems: vi.fn(),
}));
const fetchItemsMock = vi.mocked(fetchItems);

beforeEach(() => {
  fetchItemsMock.mockReset();
  fetchItemsMock.mockResolvedValue({ data: [], meta: { page: 1, page_size: 100, total: 0 } });
});

describe("item list filters in the URL", () => {
  it("reads valid filters and ignores invalid ones", () => {
    expect(
      parseItemFilters(new URLSearchParams("status=expired&q=%20fire%20&expiry_to=2026-12-22")),
    ).toEqual({ status: "expired", q: "fire", expiry_to: "2026-12-22" });
    expect(parseItemFilters(new URLSearchParams("status=bogus&q=&expiry_to=soon"))).toEqual({});
  });

  it("builds list links that round-trip", () => {
    const href = itemsListHref({ status: "expiring_7", location_id: "loc-1" });
    expect(href).toBe("/items?status=expiring_7&location_id=loc-1");
    expect(parseItemFilters(new URLSearchParams(href.split("?")[1]))).toEqual({
      status: "expiring_7",
      location_id: "loc-1",
    });
    expect(itemsListHref()).toBe("/items");
  });
});

describe("ItemsListPage", () => {
  it("applies the status filter from the URL and shows it as a removable chip", async () => {
    renderPage(<ItemsListPage />, { path: "/items?status=expired&q=fire" });
    expect(await screen.findByText("No items match these filters.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Expired (0)");
    expect(screen.getByText("Status: Expired")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Remove filter Status: Expired" })).toHaveAttribute(
      "href",
      "/items?q=fire",
    );
    expect(screen.getByRole("link", { name: "Clear filters" })).toHaveAttribute("href", "/items");
    expect(fetchItemsMock).toHaveBeenCalledWith(
      expect.objectContaining({ status: "expired", q: "fire" }),
      null,
    );
  });

  it("searches by updating the URL", async () => {
    renderPage(<ItemsListPage />, { path: "/items" });
    const box = await screen.findByRole("searchbox", { name: "Search items" });
    fireEvent.change(box, { target: { value: "licence" } });
    fireEvent.submit(box);
    expect(await screen.findByText("Search: “licence”")).toBeInTheDocument();
    expect(fetchItemsMock).toHaveBeenLastCalledWith(
      expect.objectContaining({ q: "licence" }),
      null,
    );
  });
});
