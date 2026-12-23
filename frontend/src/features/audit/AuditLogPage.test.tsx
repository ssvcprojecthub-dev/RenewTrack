import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { apiRequest, type AuditEntry } from "@/api/workspace";
import { renderPage } from "@/test/render";

import { AuditLogPage } from "./AuditLogPage";
import { describeAction, describeChanges, describeEvent } from "./describe";

vi.mock("@/api/workspace", () => ({ apiRequest: vi.fn() }));
const request = vi.mocked(apiRequest);
const ASHA = "11111111-1111-4111-8111-111111111111";

const entry = (id: number, action: string, more: Partial<AuditEntry> = {}): AuditEntry => ({
  id,
  action,
  actor_user_id: ASHA,
  actor_name: "Asha",
  entity_type: "user",
  entity_id: null,
  entity_name: null,
  item_id: null,
  item_title: null,
  changes: null,
  ip: null,
  created_at: "2027-01-15T10:00:00Z",
  ...more,
});
const LOG = [
  entry(5, "item.updated", {
    entity_type: "compliance_item",
    item_id: "i1",
    item_title: "Fire permit",
    changes: { responsible_user_id: { from: ASHA, to: "u2" } },
  }),
  entry(4, "member.updated", {
    entity_type: "membership",
    entity_name: "Ravi",
    changes: { role: { from: "staff", to: "manager" }, location_ids: { from: [], to: ["l1"] } },
  }),
  entry(3, "auth.locked", { actor_user_id: null, actor_name: null, entity_name: "Ravi" }),
  entry(2, "auth.login", { entity_name: "Asha", ip: "203.0.113.7" }),
];
let total: number;
let log: AuditEntry[];

beforeEach(() => {
  total = 60;
  log = LOG;
  request.mockReset();
  request.mockImplementation((path: string) => {
    if (path.endsWith("/members")) {
      return Promise.resolve([
        { id: "m1", user_id: ASHA, name: "Asha" },
        { id: "m2", user_id: "u2", name: "Ravi" },
      ]);
    }
    if (path.endsWith("/locations")) return Promise.resolve([{ id: "l1", name: "Main" }]);
    if (path.endsWith("/categories")) return Promise.resolve([]);
    const page = Number(new URLSearchParams(path.split("?")[1]).get("page") ?? 1);
    return Promise.resolve({ data: log, meta: { page, page_size: 25, total } });
  });
});
const open = (search = "") =>
  renderPage(<AuditLogPage />, { path: `/audit${search}`, routePath: "/audit" });
const asked = () =>
  request.mock.calls.map(([path]) => path).filter((path) => path.startsWith("/api/v1/audit"));
const list = () => screen.findByRole("list", { name: "Audit entries" });

it("says in words who did what to whom", async () => {
  open();
  await list();
  const text = screen.getAllByRole("listitem").map((li) => li.textContent);
  expect(text[0]).toContain("Asha edited an itemFire permitResponsible person: Asha → Ravi");
  expect(screen.getByRole("link", { name: "Fire permit" })).toHaveAttribute("href", "/items/i1");
  expect(text[1]).toContain("Asha changed a team memberRaviRole: staff → manager");
  expect(text[1]).toContain("Locations: — → Main");
  expect(text[2]).toContain("Ravi was locked out after too many wrong passwords");
  expect(text[3]).toMatch(/^Asha signed in(?!Asha)/);
  expect(text[3]).toContain("IP address 203.0.113.7");
});

it("keeps filters while turning pages, and starts again at page 1 with other filters", async () => {
  open();
  await list();
  fireEvent.change(screen.getByLabelText("About"), { target: { value: "items" } });
  fireEvent.change(screen.getByLabelText("Person"), { target: { value: ASHA } });
  await waitFor(() => expect(asked()).toContain(`/api/v1/audit?area=items&actor_user_id=${ASHA}`));
  fireEvent.click(await screen.findByRole("link", { name: "Next" }));
  await waitFor(() =>
    expect(asked()).toContain(`/api/v1/audit?area=items&actor_user_id=${ASHA}&page=2`),
  );
  const from = screen.getByLabelText("From");
  fireEvent.change(from, { target: { value: "2027-01-10" } });
  fireEvent.blur(from);
  await waitFor(() =>
    expect(asked().at(-1)).toBe(
      `/api/v1/audit?area=items&actor_user_id=${ASHA}&date_from=2027-01-10`,
    ),
  );
  fireEvent.click(screen.getByRole("link", { name: "Clear filters" }));
  await waitFor(() => expect(screen.getByLabelText("From")).toHaveValue(""));
  expect(screen.getByLabelText("About")).toHaveValue("");
});

it("explains dates in the wrong order without asking the server", async () => {
  open("?date_from=2027-02-01&date_to=2027-01-01");
  expect(await screen.findByRole("alert")).toHaveTextContent("must not be after");
  expect(screen.getByLabelText("To")).toHaveAttribute("aria-invalid", "true");
  expect(asked()).toEqual([]);
});

it("ignores a damaged address", async () => {
  open("?area=nonsense&actor_user_id=x&date_from=2027-99-99&page=-1");
  await list();
  expect(asked()).toEqual(["/api/v1/audit"]);
});

it.each([
  ["", "Nothing has happened yet."],
  ["?area=team", "Nothing matches these filters."],
  ["?page=9", "This page is empty."],
])("says why the list %s is empty", async (search, message) => {
  log = [];
  open(search);
  expect(await screen.findByText(message, { exact: false })).toBeInTheDocument();
});

it("offers to try again", async () => {
  request.mockRejectedValue(new Error("No connection."));
  open();
  expect(await screen.findByRole("button", { name: /try again|retry/i })).toBeInTheDocument();
});

it("has words for new values, limits and unknown actions", () => {
  const none = new Map<string, string>();
  const thresholds = { expiring_90: 90, expiring_7: 7, expiring_30: 30 };
  expect(
    describeChanges(
      entry(1, "org.status_thresholds_updated", {
        changes: { from: thresholds, to: { ...thresholds, expiring_7: 5 } },
      }),
      none,
    ),
  ).toEqual(["Expiring within (days): 7, 30, 90 → 5, 30, 90"]);
  expect(
    describeChanges(
      entry(1, "invite.created", { changes: { email: "a@b.c", role: "staff" } }),
      none,
    ),
  ).toEqual(["Email: a@b.c", "Role: staff"]);
  expect(describeAction(entry(1, "something.new"))).toBe("something.new");
  expect(describeEvent(entry(1, "item.archived")).what).toBe("archived an item");
});
