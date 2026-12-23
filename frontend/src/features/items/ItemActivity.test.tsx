import { screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { apiRequest } from "@/api/workspace";
import { renderPage } from "@/test/render";

import { ItemActivity } from "./ItemActivity";

vi.mock("@/api/workspace", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/api/workspace")>()),
  apiRequest: vi.fn(),
}));

const entry = (id: number, action: string, changes: unknown, actor: string | null = "u1") => ({
  id,
  action,
  changes,
  entity_type: action.split(".")[0] === "document" ? "document" : "compliance_item",
  actor_user_id: actor,
  actor_name: actor && "Asha",
  created_at: "2027-01-15T10:00:00Z",
});
const LOG = [
  entry(4, "document.uploaded", { name: "cert.pdf", size_bytes: 1 }),
  entry(3, "item.renewed", { expiry_date: { from: "2027-03-31", to: "2028-03-31" } }),
  entry(2, "item.updated", {
    title: { from: "Permit", to: "Fire permit" },
    responsible_user_id: { from: "u1", to: "u2" },
    cycle_type: { from: "none", to: "yearly" },
    reference_number: { from: null, to: "F-1" },
    notes: { from: "a long story", to: null },
  }),
  entry(1, "item.created", { title: "Permit", expiry_date: "2027-03-31" }, null),
];

beforeEach(() => {
  vi.mocked(apiRequest).mockImplementation((path: string) => {
    if (path.includes("/audit?item_id=item-1")) {
      return Promise.resolve({ data: LOG, meta: { total: 60 } });
    }
    if (path.endsWith("/members")) {
      return Promise.resolve([
        { user_id: "u1", name: "Asha" },
        { user_id: "u2", name: "Ravi" },
      ]);
    }
    return Promise.resolve([]);
  });
});

it("says in words who changed what, newest first", async () => {
  renderPage(<ItemActivity itemId="item-1" />);
  await screen.findByRole("list", { name: "Activity" });
  const text = screen.getAllByRole("listitem").map((li) => li.textContent);
  expect(text[0]).toContain("Asha uploaded a documentcert.pdf");
  expect(text[1]).toContain("Expiry date: 31 Mar 2027 → 31 Mar 2028");
  expect(text[2]).toContain("Title: “Permit” → “Fire permit”");
  expect(text[2]).toContain("Responsible person: Asha → Ravi");
  expect(text[2]).toContain("Renewal cycle: One-off (no fixed cycle) → Annual (12 months)");
  expect(text[2]).toContain("Reference number: — → F-1");
  expect(text[2]).toContain("Notes changed");
  expect(text[2]).not.toContain("a long story");
  expect(text[3]).toContain("Someone added this item");
  expect(screen.getByText("Showing the latest 4 of 60 changes.")).toBeInTheDocument();
});
