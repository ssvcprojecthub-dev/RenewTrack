import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { fetchItems } from "@/features/items/fetchItems";
import type { Item, ItemListQuery, ItemPage, ItemStatus } from "@/features/items/types";
import { renderPage } from "@/test/render";

import { DashboardPage } from "./DashboardPage";

vi.mock("@/features/items/fetchItems", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/features/items/fetchItems")>()),
  fetchItems: vi.fn(),
}));
const fetchItemsMock = vi.mocked(fetchItems);

function item(title: string, status: ItemStatus, days: number): Item {
  return {
    id: `id-${title}`,
    title,
    location_id: "loc",
    category_id: "cat",
    responsible_user_id: "user",
    expiry_date: "2027-03-31",
    cycle_type: "yearly",
    status,
    days_until_expiry: days,
    tags: [],
    archived: false,
  };
}

const ITEMS = [
  item("Fire Safety Certificate", "expired", -12),
  item("Pharmacy Licence", "expiring_7", 2),
  item("Trade Licence", "expiring_7", 0),
  item("Signage Permit", "healthy", 200),
];

/** Fake GET /items over a fixed list, honouring status + page_size like the API. */
function serve(items: Item[]) {
  fetchItemsMock.mockImplementation(async (query: ItemListQuery): Promise<ItemPage> => {
    const matches = items.filter((i) => !query.status || i.status === query.status);
    return {
      data: matches.slice(0, query.page_size ?? 25),
      meta: { page: 1, page_size: query.page_size ?? 25, total: matches.length },
    };
  });
}

// Braces matter: a function returned from beforeEach is run as a teardown.
beforeEach(() => {
  fetchItemsMock.mockReset();
});

describe("DashboardPage", () => {
  it("shows a loading state before data arrives", () => {
    fetchItemsMock.mockReturnValue(new Promise(() => {}));
    renderPage(<DashboardPage />);
    expect(screen.getByRole("heading", { level: 1, name: "Dashboard" })).toBeInTheDocument();
    expect(screen.getAllByText("Loading").length).toBe(5);
    expect(screen.getByText("Loading items…")).toBeInTheDocument();
  });

  it("shows a count card per status that links to the filtered item list", async () => {
    serve(ITEMS);
    renderPage(<DashboardPage />);

    const expired = await screen.findByRole("link", { name: /Expired\s*1\s*item/ });
    expect(expired).toHaveAttribute("href", "/items?status=expired");
    expect(screen.getByRole("link", { name: /Expiring in 7 days\s*2\s*items/ })).toHaveAttribute(
      "href",
      "/items?status=expiring_7",
    );
    expect(screen.getByRole("link", { name: /Expiring in 30 days\s*0\s*items/ })).toHaveAttribute(
      "href",
      "/items?status=expiring_30",
    );
    expect(screen.getByRole("link", { name: /Healthy\s*1\s*item/ })).toHaveAttribute(
      "href",
      "/items?status=healthy",
    );
  });

  it("lists items needing action this week, most urgent first, each with a text status", async () => {
    serve(ITEMS);
    renderPage(<DashboardPage />);

    const section = (await screen.findByRole("heading", { name: "Needs action this week" }))
      .parentElement!.parentElement!;
    const rows = await within(section).findAllByRole("listitem");
    expect(rows.map((r) => within(r).getByRole("link").textContent)).toEqual([
      "Fire Safety Certificate",
      "Trade Licence",
      "Pharmacy Licence",
    ]);
    expect(within(rows[0]).getByText("Expired")).toBeInTheDocument();
    expect(within(rows[0]).getByText(/Expired 12 days ago/)).toBeInTheDocument();
    expect(within(rows[1]).getByText(/Expires today/)).toBeInTheDocument();
    expect(within(rows[1]).getByRole("link")).toHaveAttribute("href", "/items/id-Trade Licence");
    expect(screen.queryByText("Signage Permit")).not.toBeInTheDocument();
  });

  it("says so when nothing needs action", async () => {
    serve([item("Signage Permit", "healthy", 200)]);
    renderPage(<DashboardPage />);
    expect(await screen.findByText("Nothing needs action this week.")).toBeInTheDocument();
  });

  it("shows an empty state with next steps for an empty organization", async () => {
    serve([]);
    renderPage(<DashboardPage />);
    expect(await screen.findByText("No compliance items yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add your first item" })).toHaveAttribute(
      "href",
      "/items/new",
    );
    expect(screen.getByRole("link", { name: "Apply an industry template" })).toBeInTheDocument();
  });

  it("does not offer to add items to a viewer", async () => {
    serve([]);
    renderPage(<DashboardPage />, { role: "viewer" });
    expect(await screen.findByText(/Ask an owner or admin/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Add your first item" })).not.toBeInTheDocument();
  });

  it("shows the API error message and request id, with a retry", async () => {
    fetchItemsMock.mockRejectedValue(
      new ApiRequestError("Authentication required", 401, "AUTH_REQUIRED", "req-123"),
    );
    renderPage(<DashboardPage />);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Authentication required");
    expect(alert).toHaveTextContent("req-123");
    expect(within(alert).getByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
