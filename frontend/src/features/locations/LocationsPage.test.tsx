import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { apiRequest, type LocationItem } from "@/api/workspace";
import { useDashboardSummary, useItems } from "@/features/items/api";
import { timezoneGroups } from "@/lib/timezones";
import { renderPage } from "@/test/render";

import { LocationsPage } from "./LocationsPage";

vi.mock("@/api/workspace", () => ({ apiRequest: vi.fn() }));
vi.mock("@/features/items/api", () => ({
  useDashboardSummary: vi.fn(),
  useItems: vi.fn(),
}));

const MAIN: LocationItem = {
  id: "loc-1",
  name: "Main Clinic",
  address: "1 High Street",
  timezone: "Asia/Kolkata",
  manager_membership_id: "mem-1",
  created_at: "2026-12-01T00:00:00Z",
};

const NORTH: LocationItem = {
  id: "loc-2",
  name: "North Branch",
  address: "22 Market Road",
  timezone: "Europe/London",
  manager_membership_id: null,
  created_at: "2026-12-02T00:00:00Z",
};

const MEMBERS = [
  {
    id: "mem-1",
    user_id: "user-1",
    email: "asha@clinic.com",
    name: "Asha Rao",
    role: "manager",
    status: "active",
    location_ids: ["loc-1"],
    created_at: "2026-12-01T00:00:00Z",
  },
];

const ORG = {
  id: "org-1",
  name: "Sunrise Clinic",
  plan: "free",
  default_timezone: "Asia/Kolkata",
  status_thresholds: { expiring_7: 7, expiring_30: 30, expiring_90: 90 },
  created_at: "2026-12-01T00:00:00Z",
};

let locationsFixture: LocationItem[] = [MAIN];

beforeEach(() => {
  locationsFixture = [MAIN];
  vi.mocked(useDashboardSummary).mockReturnValue({
    data: {
      totals: {
        expired: 1,
        expiring_7: 1,
        expiring_30: 0,
        expiring_90: 0,
        healthy: 2,
        archived: 0,
      },
      total_active: 4,
      thresholds: { expiring_7: 7, expiring_30: 30, expiring_90: 90 },
      locations: [
        {
          location_id: "loc-1",
          location_name: "Main Clinic",
          timezone: "Asia/Kolkata",
          counts: {
            expired: 1,
            expiring_7: 1,
            expiring_30: 0,
            expiring_90: 0,
            healthy: 2,
            archived: 0,
          },
          total_active: 4,
        },
        {
          location_id: "loc-2",
          location_name: "North Branch",
          timezone: "Europe/London",
          counts: {
            expired: 0,
            expiring_7: 0,
            expiring_30: 0,
            expiring_90: 0,
            healthy: 1,
            archived: 0,
          },
          total_active: 1,
        },
      ],
    },
    isPending: false,
    isError: false,
  } as unknown as ReturnType<typeof useDashboardSummary>);

  vi.mocked(useItems).mockReturnValue({
    data: {
      data: [
        {
          id: "item-1",
          title: "Fire Safety Certificate",
          location_id: "loc-1",
          category_id: "cat-1",
          responsible_user_id: "user-1",
          expiry_date: "2026-12-25",
          status: "expired",
          days_until_expiry: -6,
        },
      ],
      meta: { page: 1, page_size: 25, total: 1 },
    },
    isPending: false,
    isError: false,
  } as unknown as ReturnType<typeof useItems>);

  vi.mocked(apiRequest)
    .mockReset()
    .mockImplementation((path, init) => {
      if (!init?.method) {
        if (path === "/api/v1/org/members") return Promise.resolve(MEMBERS);
        if (path === "/api/v1/org") return Promise.resolve(ORG);
        return Promise.resolve(locationsFixture);
      }
      if (init.method === "DELETE") return Promise.resolve(undefined);
      return Promise.resolve({ ...MAIN, ...JSON.parse(init.body as string) });
    });
});

const sent = (method: string) => {
  const call = vi.mocked(apiRequest).mock.calls.find(([, init]) => init?.method === method);
  return call && { path: call[0], body: JSON.parse((call[1]!.body as string) ?? "null") };
};

describe("LocationsPage", () => {
  it("adds a location with any time zone", async () => {
    renderPage(<LocationsPage />);
    fireEvent.click(screen.getByRole("button", { name: "Add location" }));
    const dialog = within(screen.getByRole("dialog", { name: "Add a location" }));
    fireEvent.click(dialog.getByRole("button", { name: "Add location" }));
    expect(dialog.getByRole("alert")).toHaveTextContent("at least 2 characters");

    fireEvent.change(dialog.getByLabelText("Location name"), { target: { value: " Harbour " } });
    fireEvent.change(dialog.getByLabelText("Time zone"), {
      target: { value: "Pacific/Auckland" },
    });
    fireEvent.click(dialog.getByRole("button", { name: "Add location" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Harbour was added");
    expect(sent("POST")).toEqual({
      path: "/api/v1/locations",
      body: { name: "Harbour", address: null, timezone: "Pacific/Auckland" },
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("edits a location, starting from its current details", async () => {
    renderPage(<LocationsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Edit Main Clinic" }));
    const dialog = within(screen.getByRole("dialog", { name: "Edit location" }));
    expect(dialog.getByLabelText("Location name")).toHaveValue("Main Clinic");
    expect(dialog.getByLabelText("Time zone")).toHaveValue("Asia/Kolkata");
    expect(dialog.getByLabelText("Location manager (optional)")).toHaveValue("mem-1");
    fireEvent.change(dialog.getByLabelText("Address (optional)"), { target: { value: "" } });
    fireEvent.click(dialog.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Main Clinic was saved");
    expect(sent("PATCH")).toEqual({
      path: "/api/v1/locations/loc-1",
      body: { name: "Main Clinic", address: null, timezone: "Asia/Kolkata" },
    });
  });

  it("supports selecting a location manager when creating a location", async () => {
    renderPage(<LocationsPage />);
    await screen.findByText("Main Clinic");
    fireEvent.click(screen.getByRole("button", { name: "Add location" }));
    const dialog = within(screen.getByRole("dialog", { name: "Add a location" }));
    const managerSelect = dialog.getByLabelText("Location manager (optional)");
    await within(managerSelect).findByRole("option", { name: "Asha Rao (manager)" });
    fireEvent.change(dialog.getByLabelText("Location name"), { target: { value: "Annex" } });
    fireEvent.change(managerSelect, {
      target: { value: "mem-1" },
    });
    fireEvent.click(dialog.getByRole("button", { name: "Add location" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Annex was added");
    expect(sent("POST")?.body).toMatchObject({
      name: "Annex",
      manager_membership_id: "mem-1",
    });
  });

  it("displays manager, renewal status counts, free-plan capacity, and filtered search", async () => {
    locationsFixture = [MAIN, NORTH];
    renderPage(<LocationsPage />);

    expect(await screen.findByText("Manager: Asha Rao")).toBeInTheDocument();
    expect(screen.getByText("1 expired")).toBeInTheDocument();
    expect(screen.getByText("1 due in 30d")).toBeInTheDocument();
    expect(screen.getByLabelText("Plan location capacity")).toHaveTextContent(
      "Free plan: 2 of 1 location used",
    );

    fireEvent.change(screen.getByLabelText("Search locations"), { target: { value: "North" } });
    expect(screen.getByText("North Branch")).toBeInTheDocument();
    expect(screen.queryByText("Main Clinic")).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Search locations"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Filter by renewal status"), {
      target: { value: "attention" },
    });
    expect(screen.getByText("Main Clinic")).toBeInTheDocument();
    expect(screen.queryByText("North Branch")).not.toBeInTheDocument();
  });

  it("opens location details with associated renewals and filtered items link", async () => {
    renderPage(<LocationsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "View details for Main Clinic" }));
    const dialog = within(screen.getByRole("dialog", { name: "Main Clinic" }));
    expect(dialog.getByText("Fire Safety Certificate")).toBeInTheDocument();
    expect(dialog.getByRole("link", { name: "Open in Items" })).toHaveAttribute(
      "href",
      "/items?location_id=loc-1",
    );
    fireEvent.click(dialog.getByRole("button", { name: "Close location details" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("keeps the form open and explains when the plan is full", async () => {
    renderPage(<LocationsPage />);
    fireEvent.click(screen.getByRole("button", { name: "Add location" }));
    const dialog = within(screen.getByRole("dialog"));
    fireEvent.change(dialog.getByLabelText("Location name"), { target: { value: "Second" } });
    vi.mocked(apiRequest).mockRejectedValueOnce(
      new ApiRequestError("Your plan allows 1 location.", 409, "PLAN_LIMIT_LOCATIONS"),
    );
    fireEvent.click(dialog.getByRole("button", { name: "Add location" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent("allows 1 location");
    expect(dialog.getByLabelText("Location name")).toHaveValue("Second");
  });

  it("deletes only after confirmation", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    renderPage(<LocationsPage />);
    const button = await screen.findByRole("button", { name: "Delete Main Clinic" });
    fireEvent.click(button);
    expect(sent("DELETE")).toBeUndefined();
    confirm.mockReturnValue(true);
    fireEvent.click(button);
    await waitFor(() => expect(sent("DELETE")?.path).toBe("/api/v1/locations/loc-1"));
    expect(await screen.findByRole("status")).toHaveTextContent("was deleted");
  });
});

describe("timezoneGroups", () => {
  it("lists each place once, under its current name, with UTC first", () => {
    const groups = timezoneGroups("Etc/GMT+5");
    const values = groups.flatMap((g) => g.zones.map((z) => z.value));
    expect(values[0]).toBe("UTC");
    expect(new Set(values).size).toBe(values.length);
    expect(values).toContain("Asia/Kolkata");
    expect(values).not.toContain("Asia/Calcutta");
    expect(values).toContain("Etc/GMT+5");
    expect(values.length).toBeGreaterThan(300);
  });
});
