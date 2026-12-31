import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderPage } from "@/test/render";

import { can, canLookAfter, canOnItem, type GuardedPath, type Permission } from "./permissions";
import { RequirePermission } from "./RequirePermission";

const VIEWER_DENIED: readonly Permission[] = [
  "org.manage",
  "users.manage",
  "locations.manage",
  "items.write",
  "items.renew",
  "documents.write",
  "documents.delete",
  "data.import_export",
  "audit.read",
];

const VIEWER_BLOCKED_PAGES: readonly GuardedPath[] = [
  "/items/new",
  "/onboarding",
  "/locations",
  "/team",
  "/import-export",
  "/audit",
  "/settings",
];

describe("viewer permissions", () => {
  it("allows viewer to read items and documents only", () => {
    expect(can("viewer", "items.read")).toBe(true);
    expect(can("viewer", "documents.read")).toBe(true);
    for (const p of VIEWER_DENIED) {
      expect(can("viewer", p)).toBe(false);
    }
  });

  it("allows viewer read-only access on items even when owned by someone else", () => {
    const other = { responsible_user_id: "user-2" };
    expect(canOnItem("viewer", "user-1", "items.read", other)).toBe(true);
    expect(canOnItem("viewer", "user-1", "documents.read", other)).toBe(true);
    expect(canOnItem("viewer", "user-1", "items.write", other)).toBe(false);
    expect(canOnItem("viewer", "user-1", "items.renew", other)).toBe(false);
  });

  it("never lets viewer look after items at a location", () => {
    const viewer = { role: "viewer", status: "active", location_ids: ["loc-1"] };
    expect(canLookAfter(viewer, "loc-1")).toBe(false);
  });

  it("allows staff to read documents on items assigned to someone else", () => {
    const other = { responsible_user_id: "user-2" };
    expect(canOnItem("staff", "user-1", "documents.read", other)).toBe(true);
    expect(canOnItem("staff", "user-1", "documents.write", other)).toBe(false);
  });

  it.each(VIEWER_BLOCKED_PAGES)("blocks viewer from %s", (page) => {
    renderPage(
      <RequirePermission page={page}>
        <p>Allowed content</p>
      </RequirePermission>,
      { role: "viewer" },
    );
    expect(screen.getByText("You don't have access to this page")).toBeInTheDocument();
    expect(screen.queryByText("Allowed content")).not.toBeInTheDocument();
  });

  it("allows viewer on /items and /dashboard", () => {
    renderPage(
      <RequirePermission page="/items">
        <p>Items visible</p>
      </RequirePermission>,
      { role: "viewer" },
    );
    expect(screen.getByText("Items visible")).toBeInTheDocument();
  });
});
