import { screen } from "@testing-library/react";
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
    expect(parseItemFilters(new URLSearchParams("status=expired&q=%20fire%20"))).toEqual({
      status: "expired",
      q: "fire",
    });
    expect(parseItemFilters(new URLSearchParams("status=bogus&q="))).toEqual({});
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
  it("applies the status filter from the URL and shows it", async () => {
    renderPage(<ItemsListPage />, { path: "/items?status=expired" });
    expect(await screen.findByText("No items match these filters.")).toBeInTheDocument();
    expect(screen.getByText("Expired")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Clear filters" })).toHaveAttribute("href", "/items");
    expect(fetchItemsMock).toHaveBeenCalledWith(
      expect.objectContaining({ status: "expired" }),
      null,
    );
  });
});
