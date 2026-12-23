import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { apiRequest } from "@/api/workspace";
import type { Role } from "@/features/auth/AuthProvider";
import { fetchMe } from "@/features/auth/fetchMe";
import { renderPage } from "@/test/render";

import { ItemFormPage } from "./ItemFormPage";

vi.mock("@/features/auth/fetchMe", () => ({ fetchMe: vi.fn() }));
vi.mock("@/api/workspace", () => ({ apiRequest: vi.fn() }));
const request = vi.mocked(apiRequest);

const person = (id: string, role: string, location_ids: string[] = [], status = "active") => ({
  user_id: id,
  id: `m-${id}`,
  name: id,
  email: `${id}@example.com`,
  role,
  status,
  location_ids,
});
const MEMBERS = [
  person("olivia", "owner"),
  person("maya", "manager", ["main"]),
  person("sam", "staff", ["east"]),
  person("vera", "viewer", ["main", "east"]),
  person("gone", "manager", ["main"], "deactivated"),
];
const ITEM = {
  id: "item-1",
  title: "Fire permit",
  location_id: "main",
  category_id: "permits",
  responsible_user_id: "gone",
  expiry_date: "2027-03-31",
  issue_date: null,
  cycle_type: "custom",
  cycle_custom_days: 45,
  issuing_authority: "City",
  reference_number: null,
  notes: null,
};
let locations = [
  { id: "main", name: "Main" },
  { id: "east", name: "East" },
];
let save: () => Promise<unknown>;

beforeEach(() => {
  locations = [
    { id: "main", name: "Main" },
    { id: "east", name: "East" },
  ];
  save = () => Promise.resolve({ ...ITEM, id: "new-1" });
  request.mockReset();
  request.mockImplementation((path: string, init?: RequestInit) => {
    if (path.endsWith("/locations")) return Promise.resolve(locations);
    if (path.endsWith("/members")) return Promise.resolve(MEMBERS);
    if (path.endsWith("/categories")) {
      return Promise.resolve(
        init ? { id: "new-cat", name: "Tax" } : [{ id: "permits", name: "Permits" }],
      );
    }
    return init ? save() : Promise.resolve(ITEM);
  });
});

async function open(path = "/items/new", role: Role = "owner", user = "olivia") {
  vi.mocked(fetchMe).mockResolvedValue({
    user_id: user,
    name: user,
    organization_name: "Clinic",
    role,
    location_ids: ["main", "east"],
  });
  renderPage(<ItemFormPage />, {
    path,
    role,
    routePath: path === "/items/new" ? path : "/items/:itemId/edit",
    routes: [{ path: "/items/:itemId", element: <h1>Item page</h1> }],
  });
  await screen.findByLabelText("Title");
}
const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const submit = () => fireEvent.click(screen.getByRole("button", { name: /Create item|Save ch/ }));
const saved = () => {
  const call = request.mock.calls.find(([path, init]) => init && !path.endsWith("/categories"));
  return call && { path: call[0], ...call[1], body: JSON.parse(call[1]!.body as string) };
};
const people = () =>
  within(screen.getByLabelText("Responsible person"))
    .getAllByRole("option")
    .slice(1)
    .map((o) => (o as HTMLOptionElement).value);

describe("adding an item", () => {
  it("explains every problem next to its field and goes to the first one", async () => {
    await open();
    submit();
    for (const [label, message] of [
      ["Title", "at least 2 characters"],
      ["Location", "Choose a location."],
      ["Responsible person", "Choose who is responsible."],
      ["Category", "Choose a category"],
      ["Expiry date", "Enter the expiry date."],
    ]) {
      expect(screen.getByLabelText(label)).toHaveAttribute("aria-invalid", "true");
      expect(screen.getByLabelText(label)).toHaveAccessibleDescription(
        expect.stringContaining(message),
      );
    }
    expect(screen.getByLabelText("Title")).toHaveFocus();
    type("Title", "Fire permit");
    expect(screen.getByLabelText("Title")).not.toHaveAttribute("aria-invalid");
    expect(saved()).toBeUndefined();
  });

  it("checks the dates and the custom cycle", async () => {
    await open();
    type("Issue date (optional)", "2027-03-31");
    type("Expiry date", "2027-03-31");
    type("Renewal cycle", "custom");
    type("Days between renewals", "1.5");
    submit();
    expect(screen.getByLabelText("Issue date (optional)")).toHaveAccessibleDescription(
      "The issue date must be before the expiry date.",
    );
    expect(screen.getByLabelText("Days between renewals")).toHaveAccessibleDescription(
      "Enter a whole number of days from 1 to 3650.",
    );
  });

  it("sends what was entered and opens the new item", async () => {
    await open();
    type("Title", "  Fire permit ");
    type("Location", "main");
    type("Category", "permits");
    type("Expiry date", "2027-03-31");
    type("Reference number (optional)", "F-1");
    submit();
    expect(await screen.findByRole("heading", { name: "Item page" })).toBeInTheDocument();
    expect(saved()).toMatchObject({ path: "/api/v1/items", method: "POST" });
    expect(saved()!.body).toEqual({
      title: "Fire permit",
      location_id: "main",
      responsible_user_id: "olivia",
      category_id: "permits",
      expiry_date: "2027-03-31",
      issue_date: null,
      cycle_type: "yearly",
      cycle_custom_days: null,
      issuing_authority: null,
      reference_number: "F-1",
      notes: null,
    });
  });

  it("previews the next expiry date as the cycle changes", async () => {
    await open();
    expect(screen.queryByText(/When you renew/)).not.toBeInTheDocument(); // no date yet
    type("Expiry date", "2027-01-31");
    expect(screen.getByText(/31 Jan 2028 is suggested/)).toBeInTheDocument();
    type("Renewal cycle", "monthly");
    expect(screen.getByText(/28 Feb 2027 is suggested/)).toBeInTheDocument();
    type("Renewal cycle", "custom");
    expect(screen.queryByText(/is suggested/)).not.toBeInTheDocument();
    type("Days between renewals", "45");
    expect(screen.getByText(/17 Mar 2027 is suggested/)).toBeInTheDocument();
    type("Days between renewals", "4.5");
    expect(screen.queryByText(/is suggested/)).not.toBeInTheDocument();
    type("Renewal cycle", "none");
    expect(screen.getByText(/You enter the new expiry date/)).toBeInTheDocument();
  });

  it("offers only cycles that the API knows", async () => {
    await open();
    const options = within(screen.getByLabelText("Renewal cycle")).getAllByRole("option");
    expect(options.map((o) => (o as HTMLOptionElement).value)).toEqual([
      "none",
      "monthly",
      "quarterly",
      "yearly",
      "custom",
    ]);
  });

  it("offers only people who can look after items at the location", async () => {
    await open();
    expect(screen.getByLabelText("Responsible person")).toBeDisabled();
    type("Location", "main");
    expect(people()).toEqual(["olivia", "maya"]);
    type("Responsible person", "maya");
    type("Location", "east");
    expect(people()).toEqual(["olivia", "sam"]);
    expect(screen.getByLabelText("Responsible person")).toHaveValue("olivia"); // maya is not there
  });

  it("lets staff add items only for themselves, and fills in the only location", async () => {
    locations = [{ id: "east", name: "East" }];
    await open("/items/new", "staff", "sam");
    expect(screen.getByLabelText("Location")).toHaveValue("east");
    expect(people()).toEqual(["sam"]);
    expect(screen.getByLabelText("Responsible person")).toHaveValue("sam");
  });

  it("adds a category with Enter, without sending the form", async () => {
    await open();
    type("New category name", "Tax");
    fireEvent.keyDown(screen.getByLabelText("New category name"), { key: "Enter" });
    await waitFor(() => expect(screen.getByLabelText("New category name")).toHaveValue(""));
    const posts = request.mock.calls.filter(([, init]) => init?.method === "POST");
    expect(posts.map(([path]) => path)).toEqual(["/api/v1/items/categories"]);
    expect(screen.queryByText("Enter a title of at least 2 characters.")).not.toBeInTheDocument();
  });

  it("keeps what was entered when the server refuses it", async () => {
    save = () =>
      Promise.reject(new ApiRequestError("Your plan allows 10 items.", 409, "PLAN_LIMIT_ITEMS"));
    await open();
    type("Title", "Fire permit");
    type("Location", "main");
    type("Category", "permits");
    type("Expiry date", "2027-03-31");
    submit();
    expect(await screen.findByRole("alert")).toHaveTextContent("Your plan allows 10 items.");
    expect(screen.getByLabelText("Title")).toHaveValue("Fire permit");
  });
});

describe("editing an item", () => {
  it("starts from the saved values and keeps a person who left", async () => {
    await open("/items/item-1/edit");
    expect(screen.getByLabelText("Title")).toHaveValue("Fire permit");
    expect(screen.getByLabelText("Location")).toBeDisabled();
    expect(screen.getByLabelText("Responsible person")).toHaveValue("gone");
    expect(people()).toEqual(["olivia", "maya", "gone"]);
    expect(screen.queryByLabelText("Expiry date")).not.toBeInTheDocument(); // changed by renewing
    expect(screen.getByText(/15 May 2027 is suggested/)).toBeInTheDocument();
    type("Days between renewals", "60");
    submit();
    await screen.findByRole("heading", { name: "Item page" });
    expect(saved()).toMatchObject({ path: "/api/v1/items/item-1", method: "PATCH" });
    expect(saved()!.body).toMatchObject({ cycle_type: "custom", cycle_custom_days: 60 });
    expect(saved()!.body).not.toHaveProperty("location_id");
  });
});
