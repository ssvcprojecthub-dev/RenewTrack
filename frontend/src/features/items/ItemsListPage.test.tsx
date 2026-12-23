import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderPage } from "@/test/render";

import { apiDownload } from "@/api/workspace";

import { fetchFilterOptions, fetchItems } from "./fetchItems";
import { itemsListHref, parseItemFilters } from "./filters";
import { ItemsListPage } from "./ItemsListPage";
import type { Item } from "./types";

vi.mock("./fetchItems", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./fetchItems")>()),
  fetchItems: vi.fn(),
  fetchFilterOptions: vi.fn(),
}));
vi.mock("@/api/workspace", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/api/workspace")>()),
  apiDownload: vi.fn(),
}));
const fetchItemsMock = vi.mocked(fetchItems);
const download = vi.mocked(apiDownload);

const item = (n: number): Item => ({
  id: `item-${n}`,
  title: `Permit ${n}`,
  location_id: "loc-1",
  category_id: "cat-1",
  responsible_user_id: "user-1",
  expiry_date: "2099-01-01",
  cycle_type: "yearly",
  status: "healthy",
  days_until_expiry: 900,
  tags: [],
  archived: false,
});
const lastQuery = () => fetchItemsMock.mock.lastCall![0];

beforeEach(() => {
  fetchItemsMock.mockReset();
  fetchItemsMock.mockResolvedValue({ data: [], meta: { page: 1, page_size: 25, total: 0 } });
  vi.mocked(fetchFilterOptions).mockResolvedValue({
    locations: [
      { id: "loc-1", name: "Main Clinic" },
      { id: "loc-2", name: "East Branch" },
    ],
    categories: [{ id: "cat-1", name: "Permits" }],
    people: [{ id: "user-1", name: "Asha" }],
  });
  download.mockReset().mockResolvedValue(undefined);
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

  it("keeps the order and page, unless they are the usual ones", () => {
    const read = (qs: string) => parseItemFilters(new URLSearchParams(qs));
    const href = itemsListHref({ category_id: "cat-1", sort: "-title", page: 3 });
    expect(href).toBe("/items?category_id=cat-1&sort=-title&page=3");
    expect(read(href.split("?")[1]!)).toEqual({ category_id: "cat-1", sort: "-title", page: 3 });
    expect(itemsListHref({ sort: "expiry_date", page: 1 })).toBe("/items");
    for (const page of ["0", "1", "-2", "1.5", "x", "99999999"]) {
      expect(read(`page=${page}&sort=cost`)).toEqual({});
    }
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

  it("shows archived items only when asked, and keeps that in the URL", async () => {
    renderPage(<ItemsListPage />, { path: "/items?q=fire" });
    const toggle = await screen.findByRole("checkbox", { name: "Show archived items" });
    expect(toggle).not.toBeChecked();
    fireEvent.click(toggle);
    expect(await screen.findByRole("checkbox", { name: "Show archived items" })).toBeChecked();
    expect(fetchItemsMock).toHaveBeenLastCalledWith(
      expect.objectContaining({ q: "fire", include_archived: true }),
      null,
    );
    expect(screen.getByRole("link", { name: "Clear filters" })).toHaveAttribute(
      "href",
      "/items?include_archived=true",
    );
  });

  it("needs no toggle when a status is chosen", async () => {
    renderPage(<ItemsListPage />, { path: "/items?status=archived" });
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Archived");
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });

  it("combines filters, names them, and starts at the first page again", async () => {
    renderPage(<ItemsListPage />, { path: "/items?q=fire&page=3" });
    const location = screen.getByLabelText("Location");
    await within(location).findByRole("option", { name: "East Branch" });
    fireEvent.change(location, { target: { value: "loc-2" } });
    expect(await screen.findByText("Location: East Branch")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Category"), { target: { value: "cat-1" } });
    fireEvent.change(screen.getByLabelText("Responsible person"), { target: { value: "user-1" } });
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "expiring_30" } });
    fireEvent.change(screen.getByLabelText("Sort by"), { target: { value: "title" } });
    expect(await screen.findByText("Responsible: Asha")).toBeInTheDocument();
    await waitFor(() =>
      expect(lastQuery()).toEqual({
        q: "fire",
        location_id: "loc-2",
        category_id: "cat-1",
        responsible_user_id: "user-1",
        status: "expiring_30",
        sort: "title",
        page_size: 25,
      }),
    );
    fireEvent.click(screen.getByRole("link", { name: "Remove filter Category: Permits" }));
    await waitFor(() => expect(lastQuery()).not.toHaveProperty("category_id", "cat-1"));
    fireEvent.click(screen.getByRole("link", { name: "Clear filters" }));
    await waitFor(() => expect(lastQuery()).toEqual({ sort: "title", page_size: 25 }));
    expect(screen.getByLabelText("Location")).toHaveDisplayValue("All locations");
  });

  it("goes through the pages and keeps the filters", async () => {
    fetchItemsMock.mockImplementation(async ({ page = 1 }) => ({
      data: [item(page)],
      meta: { page, page_size: 25, total: 60 },
    }));
    renderPage(<ItemsListPage />, { path: "/items?q=permit" });
    expect(await screen.findByText("Showing 1–25 of 60")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Previous" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Next" }));
    expect(await screen.findByText("Permit 2")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Next" }));
    expect(await screen.findByText("Showing 51–60 of 60")).toBeInTheDocument();
    expect(lastQuery()).toMatchObject({ q: "permit", page: 3 });
    expect(screen.queryByRole("link", { name: "Next" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Previous" })).toHaveAttribute(
      "href",
      "/items?q=permit&page=2",
    );
  });

  it("offers a way back from a page that no longer exists", async () => {
    fetchItemsMock.mockResolvedValue({ data: [], meta: { page: 9, page_size: 25, total: 3 } });
    renderPage(<ItemsListPage />, { path: "/items?q=permit&page=9" });
    expect(await screen.findByRole("link", { name: "Go to the first page" })).toHaveAttribute(
      "href",
      "/items?q=permit",
    );
  });

  it("exports the filtered list, for those who may", async () => {
    fetchItemsMock.mockResolvedValue({
      data: [item(1)],
      meta: { page: 2, page_size: 25, total: 26 },
    });
    download.mockRejectedValueOnce(new Error("The server is busy."));
    const page = renderPage(<ItemsListPage />, { path: "/items?status=healthy&page=2" });
    await screen.findByText("Permit 1");
    fireEvent.click(screen.getByRole("button", { name: "Export" }));
    expect(download).toHaveBeenCalledWith(
      "/api/v1/items/export?status=healthy",
      "renewtrack-items.csv",
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("The server is busy.");
    page.unmount();
    renderPage(<ItemsListPage />, { path: "/items", role: "staff" });
    await screen.findByText("Permit 1");
    expect(screen.queryByRole("button", { name: "Export" })).not.toBeInTheDocument();
  });
});
