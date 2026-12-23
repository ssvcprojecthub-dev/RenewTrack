import { screen, within, waitFor } from "@testing-library/react";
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
import { fetchMe } from "@/features/auth/fetchMe";
import { renderPage } from "@/test/render";

import { DashboardPage } from "./DashboardPage";
import { fetchActivity } from "./fetchActivity";

vi.mock("@/features/auth/fetchMe", () => ({ fetchMe: vi.fn() }));
vi.mock("./fetchActivity", () => ({ fetchActivity: vi.fn() }));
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

/** Fake GET /dashboard/summary + GET /items over a fixed list, honouring the due date, person and page size. */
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
    locations: ["Main Clinic", "East Branch"].map((name) => ({
      location_id: name,
      location_name: name,
      timezone: "UTC",
      counts: totals,
      total_active: items.length,
    })),
  };
  fetchSummaryMock.mockResolvedValue(summary);
  fetchItemsMock.mockImplementation(async (query: ItemListQuery): Promise<ItemPage> => {
    const matches = items
      .filter(
        (i) =>
          !i.archived &&
          (!query.expiry_to || i.days_until_expiry <= 7) &&
          (!query.responsible_user_id || i.responsible_user_id === query.responsible_user_id),
      )
      .sort((a, b) => a.days_until_expiry - b.days_until_expiry);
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
  vi.mocked(fetchActivity).mockReset();
  vi.mocked(fetchActivity).mockResolvedValue([
    {
      id: 1,
      actor_user_id: "user-1",
      actor_name: "Asha",
      action: "item.renewed",
      entity_type: "compliance_item",
      entity_id: "item-1",
      entity_name: null,
      item_id: "item-1",
      item_title: "Fire permit",
      changes: null,
      ip: null,
      created_at: "2026-12-01T10:00:00Z",
    },
  ]);
  vi.mocked(fetchMe).mockResolvedValue({
    user_id: "user-1",
    name: "Asha",
    organization_name: "Clinic",
    role: "owner",
    location_ids: ["loc"],
  });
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

  it.each([
    ["owner", /across your organization/, true, true, 6],
    ["admin", /every location, person and renewal/, true, true, 5],
    ["manager", /at the locations you manage/, true, false, 4],
    ["staff", /you're responsible for/, false, false, 3],
    ["viewer", /Read-only view/, true, false, 1],
  ] as const)(
    "gives a %s their own dashboard",
    async (role, intro, byLocation, activity, quickActions) => {
      serve(ITEMS);
      renderPage(<DashboardPage />, { role });
      const quick = await screen.findByRole("region", { name: "Quick actions" });
      expect(within(quick).getAllByRole("link")).toHaveLength(quickActions);
      expect(screen.getByText(intro)).toBeInTheDocument();
      await screen.findByRole("link", { name: card("Archived") }); // counts have loaded
      expect(screen.queryByRole("region", { name: "By location" }) !== null).toBe(byLocation);
      expect(screen.queryByRole("region", { name: "Recent activity" }) !== null).toBe(activity);
      expect(vi.mocked(fetchActivity).mock.calls.length > 0).toBe(activity);
      if (activity) {
        const recent = screen.getByRole("region", { name: "Recent activity" });
        await waitFor(() => expect(recent).toHaveTextContent("Asha renewed an item: Fire permit"));
      }
    },
  );

  it("counts and lists only a staff member's own items", async () => {
    serve([
      { ...item("My permit", "expired", -1), responsible_user_id: "user-1" },
      item("Someone else's permit", "expired", -2),
    ]);
    renderPage(<DashboardPage />, { role: "staff" });
    const section = await screen.findByRole("region", { name: /Your renewals to do/ });
    expect(await within(section).findByText("My permit")).toBeInTheDocument();
    expect(within(section).queryByText("Someone else's permit")).not.toBeInTheDocument();
    expect(fetchSummaryMock).toHaveBeenCalledWith({ mine: true }, null);
    expect(screen.getByRole("link", { name: card("Expired") })).toHaveAttribute(
      "href",
      "/items?status=expired&responsible_user_id=user-1",
    );
  });

  it("tells a manager without a location what to do", async () => {
    serve([]);
    vi.mocked(fetchMe).mockResolvedValue({
      user_id: "user-1",
      name: "Asha",
      organization_name: "Clinic",
      role: "manager",
      location_ids: [],
    });
    renderPage(<DashboardPage />, { role: "manager" });
    expect(await screen.findByText(/aren't assigned to a location yet/)).toBeInTheDocument();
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
