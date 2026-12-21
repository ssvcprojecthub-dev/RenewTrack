import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { fetchDashboardSummary } from "@/features/items/fetchDashboard";
import { fetchItems } from "@/features/items/fetchItems";
import type {
  DashboardSummary,
  Item,
  ItemListQuery,
  ItemPage,
  ItemStatus,
  StatusCountsMap,
} from "@/features/items/types";
import { localDatePlus } from "@/lib/dates";
import { renderPage } from "@/test/render";

import { DashboardPage } from "./DashboardPage";

vi.mock("@/features/items/fetchItems", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/features/items/fetchItems")>()),
  fetchItems: vi.fn(),
}));
vi.mock("@/features/items/fetchDashboard", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/features/items/fetchDashboard")>()),
  fetchDashboardSummary: vi.fn(),
}));
const fetchItemsMock = vi.mocked(fetchItems);
const fetchSummaryMock = vi.mocked(fetchDashboardSummary);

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
    archived: status === "archived",
  };
}

const ITEMS = [
  item("Fire Safety Certificate", "expired", -12),
  item("Pharmacy Licence", "expiring_7", 2),
  item("Trade Licence", "expiring_7", 0),
  item("Signage Permit", "healthy", 200),
  item("Old Lease", "archived", -40),
];

/** Fake GET /dashboard/summary + GET /items over a fixed list, honouring status + page_size. */
function serve(items: Item[]) {
  const totals: StatusCountsMap = {
    expired: 0,
    expiring_7: 0,
    expiring_30: 0,
    expiring_90: 0,
    healthy: 0,
    archived: 0,
  };
  for (const it of items) {
    totals[it.status] += 1;
  }
  const summary: DashboardSummary = {
    totals,
    total_active:
      totals.expired + totals.expiring_7 + totals.expiring_30 + totals.expiring_90 + totals.healthy,
    thresholds: { expiring_7: 7, expiring_30: 30, expiring_90: 90 },
    locations: [],
  };
  fetchSummaryMock.mockResolvedValue(summary);
  fetchItemsMock.mockImplementation(async (query: ItemListQuery): Promise<ItemPage> => {
    const matches = items.filter((i) => !query.status || i.status === query.status);
    return {
      data: matches.slice(0, query.page_size ?? 25),
      meta: { page: 1, page_size: query.page_size ?? 25, total: matches.length },
    };
  });
}

const card = (label: string) => new RegExp(`^\\d+\\s*${label}\\s*View list$`);

// Braces matter: a function returned from beforeEach is run as a teardown.
beforeEach(() => {
  fetchItemsMock.mockReset();
  fetchSummaryMock.mockReset();
});

describe("DashboardPage", () => {
  it("shows a greeting and loading states before data arrives", () => {
    fetchItemsMock.mockReturnValue(new Promise(() => {}));
    fetchSummaryMock.mockReturnValue(new Promise(() => {}));
    renderPage(<DashboardPage />);
    expect(
      screen.getByRole("heading", { level: 1, name: /^Good (morning|afternoon|evening)$/ }),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Loading").length).toBe(6);
    expect(screen.getByText("Loading items…")).toBeInTheDocument();
  });

  it("shows a count card per status, including archived, linking to the filtered list", async () => {
    serve(ITEMS);
    renderPage(<DashboardPage />);

    const expired = await screen.findByRole("link", { name: card("Expired") });
    expect(expired).toHaveTextContent("1");
    expect(expired).toHaveAttribute("href", "/items?status=expired");
    expect(screen.getByRole("link", { name: card("Expiring in 7 days") })).toHaveAttribute(
      "href",
      "/items?status=expiring_7",
    );
    expect(screen.getByRole("link", { name: card("Expiring in 30 days") })).toHaveTextContent("0");
    expect(screen.getByRole("link", { name: card("Archived") })).toHaveAttribute(
      "href",
      "/items?status=archived",
    );
  });

  it("lists items needing action this week, most urgent first, each with a text status", async () => {
    serve(ITEMS);
    renderPage(<DashboardPage />);

    const section = await screen.findByRole("region", { name: /Needs action this week/ });
    const rows = await within(section).findAllByRole("listitem");
    expect(rows.map((r) => within(r).getByRole("link").textContent)).toEqual([
      expect.stringContaining("Fire Safety Certificate"),
      expect.stringContaining("Trade Licence"),
      expect.stringContaining("Pharmacy Licence"),
    ]);
    // Badge is rendered for both layouts; CSS shows one (jsdom applies no CSS).
    expect(within(rows[0]).getAllByText("Expired").length).toBeGreaterThan(0);
    expect(within(rows[0]).getAllByText("Expired 12 days ago").length).toBeGreaterThan(0);
    expect(within(rows[1]).getByRole("link")).toHaveAttribute("href", "/items/id-Trade Licence");
    expect(within(section).queryByText("Signage Permit")).not.toBeInTheDocument();
    expect(within(section).getByText("3")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "View all" })).toHaveAttribute(
      "href",
      `/items?expiry_to=${localDatePlus(7)}`,
    );
  });

  it("shows renewal health with a text legend", async () => {
    serve(ITEMS);
    renderPage(<DashboardPage />);
    const health = await screen.findByRole("region", { name: "Renewal health" });
    // 4 active items, 1 expired → 75% not expired.
    expect(await within(health).findByRole("img", { name: /75% of active items/ })).toBeVisible();
    expect(within(health).getByText("Expired (1)")).toBeInTheDocument();
    expect(within(health).getByText("Archived (1)")).toBeInTheDocument();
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

  it("offers role-appropriate quick actions", async () => {
    serve(ITEMS);
    renderPage(<DashboardPage />, { role: "viewer" });
    const quick = await screen.findByRole("region", { name: "Quick actions" });
    expect(within(quick).getByRole("link", { name: /View calendar/ })).toBeInTheDocument();
    expect(within(quick).queryByRole("link", { name: /Add a new item/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Add Item" })).not.toBeInTheDocument();
  });

  it("does not offer to add items to a viewer in the empty state", async () => {
    serve([]);
    renderPage(<DashboardPage />, { role: "viewer" });
    expect(await screen.findByText(/Ask an owner or admin/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Add your first item" })).not.toBeInTheDocument();
  });

  it("shows the API error message and request id, with a retry", async () => {
    fetchSummaryMock.mockRejectedValue(
      new ApiRequestError("Authentication required", 401, "AUTH_REQUIRED", "req-123"),
    );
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
