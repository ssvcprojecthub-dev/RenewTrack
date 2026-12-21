import { useQueryClient } from "@tanstack/react-query";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AppLayout } from "@/components/layout/AppLayout";
import { renderPage } from "@/test/render";

import { useAuth, type Role } from "./AuthProvider";
import { fetchMe, type Me } from "./fetchMe";
import { can, canOnItem, PAGE_NEEDS, type GuardedPath } from "./permissions";
import { RequireAuth } from "./RequireAuth";
import { RequirePermission } from "./RequirePermission";

vi.mock("./fetchMe", () => ({ fetchMe: vi.fn() }));

const me = (role: Role): Me => ({
  user_id: "user-1",
  name: "Asha Rao",
  organization_name: "Clinic",
  role,
  location_ids: ["loc-1"],
});

beforeEach(() => {
  vi.stubGlobal("scrollTo", vi.fn());
  vi.mocked(fetchMe).mockReset();
});

const EVERYONE = ["Dashboard", "Items", "Calendar", "Notifications"];
const SIDEBAR: Record<Role, string[]> = {
  owner: [...EVERYONE, "Locations", "Users & Roles", "Import / Export", "Audit log", "Settings"],
  admin: [...EVERYONE, "Locations", "Users & Roles", "Import / Export", "Audit log"],
  manager: [...EVERYONE, "Import / Export"],
  staff: EVERYONE,
  viewer: EVERYONE,
};
const ROLES = Object.keys(SIDEBAR) as Role[];

describe("sidebar", () => {
  it.each(ROLES)("shows a %s only their pages", async (role) => {
    vi.mocked(fetchMe).mockResolvedValue(me(role));
    renderPage(<AppLayout />, { role });
    const nav = screen.getByRole("navigation", { name: "Main" });
    const labels = within(nav)
      .getAllByRole("link")
      .map((a) => a.textContent);
    expect(labels).toEqual(SIDEBAR[role]);
    expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
  });

  it("follows the server when an admin has changed the user's role", async () => {
    vi.mocked(fetchMe).mockResolvedValue(me("viewer"));
    renderPage(<AppLayout />, { role: "owner" });
    await waitFor(() =>
      expect(screen.queryByRole("link", { name: "Settings" })).not.toBeInTheDocument(),
    );
    expect(screen.getByText("Viewer")).toBeInTheDocument();
  });
});

describe("page guards", () => {
  const pages = Object.keys(PAGE_NEEDS) as GuardedPath[];

  it.each(ROLES)("lets a %s open exactly the pages their permissions allow", (role) => {
    for (const page of pages) {
      const { unmount } = renderPage(
        <RequirePermission page={page}>
          <h1>The page</h1>
        </RequirePermission>,
        { role },
      );
      const allowed = can(role, PAGE_NEEDS[page]);
      expect(screen.queryByText("The page") !== null, `${role} ${page}`).toBe(allowed);
      expect(screen.queryByText(/don't have access/) !== null, `${role} ${page}`).toBe(!allowed);
      unmount();
    }
  });
});

describe("canOnItem", () => {
  it("limits staff to items they are responsible for", () => {
    const own = { responsible_user_id: "user-1" };
    const other = { responsible_user_id: "user-2" };
    expect(canOnItem("staff", "user-1", "items.renew", own)).toBe(true);
    expect(canOnItem("staff", "user-1", "items.renew", other)).toBe(false);
    expect(canOnItem("staff", undefined, "items.write", own)).toBe(false);
    expect(canOnItem("staff", "user-1", "items.read", other)).toBe(true);
    expect(canOnItem("manager", "user-1", "items.write", other)).toBe(true);
    expect(canOnItem("viewer", "user-1", "items.write", own)).toBe(false);
  });
});

describe("signing out", () => {
  it("does not send the next user to the previous user's page", async () => {
    vi.mocked(fetchMe).mockResolvedValue(me("owner"));
    const Login = () => <p>from: {JSON.stringify(useLocation().state)}</p>;
    renderPage(
      <RequireAuth>
        <AppLayout />
      </RequireAuth>,
      { path: "/settings", routes: [{ path: "/login", element: <Login /> }] },
    );
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByText("from: null")).toBeInTheDocument();
  });

  it("forgets the previous user's data", () => {
    let cached: unknown = "not read";
    function Probe() {
      const client = useQueryClient();
      const { signOut } = useAuth();
      return (
        <button
          onClick={() => {
            client.setQueryData(["items"], "private");
            signOut();
            cached = client.getQueryData(["items"]);
          }}
        >
          Leave
        </button>
      );
    }
    renderPage(<Probe />);
    fireEvent.click(screen.getByRole("button", { name: "Leave" }));
    expect(cached).toBeUndefined();
  });
});
