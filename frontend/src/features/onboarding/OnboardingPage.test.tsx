import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { apiRequest } from "@/api/workspace";
import type { Role } from "@/features/auth/AuthProvider";
import { fetchMe } from "@/features/auth/fetchMe";
import { renderPage } from "@/test/render";

import { OnboardingPage } from "./OnboardingPage";

vi.mock("@/features/auth/fetchMe", () => ({ fetchMe: vi.fn() }));
vi.mock("@/api/workspace", () => ({ apiRequest: vi.fn() }));
const request = vi.mocked(apiRequest);

const suggestion = (id: string, title: string, already_there = false) => ({
  id,
  title,
  category: "Safety",
  default_cycle: "yearly",
  default_custom_days: null,
  hint: null,
  already_there,
});
const CLINIC = {
  id: "clinic",
  industry: "clinic",
  name: "Clinic",
  description: "For clinics.",
  items: [
    suggestion("fire", "Fire certificate"),
    suggestion("waste", "Waste permit"),
    suggestion("lab", "Calibration"),
  ],
};
const person = (user_id: string, role: string, location_ids: string[] = []) => ({
  id: `m-${user_id}`,
  user_id,
  name: user_id,
  email: `${user_id}@example.com`,
  role,
  status: "active",
  location_ids,
});
const MEMBERS = [
  person("olivia", "owner"),
  person("maya", "manager", ["main"]),
  person("sam", "staff", ["main", "east"]),
  person("vera", "viewer", ["main"]),
];
const MAIN = { id: "main", name: "Main" };
const EAST = { id: "east", name: "East" };
let locations: { id: string; name: string }[];
let apply: () => Promise<unknown>;

beforeEach(() => {
  locations = [MAIN];
  apply = () => Promise.resolve({ created_count: 2, item_ids: ["a", "b"] });
  request.mockReset();
  request.mockImplementation((path: string) => {
    if (path.endsWith("/apply")) return apply();
    if (path.endsWith("/locations")) return Promise.resolve(locations);
    if (path.endsWith("/members")) return Promise.resolve(MEMBERS);
    if (path.endsWith("/templates")) return Promise.resolve([CLINIC]);
    const items = CLINIC.items.map((i) => ({
      ...i,
      already_there: i.id === "waste" && path.endsWith("location_id=main"),
    }));
    return Promise.resolve({ ...CLINIC, items });
  });
});

function open(path = "/onboarding?template=clinic", role: Role = "owner", user = "olivia") {
  vi.mocked(fetchMe).mockResolvedValue({
    user_id: user,
    name: user,
    organization_name: "Org",
    role,
    location_ids: ["main", "east"],
  });
  renderPage(<OnboardingPage />, { path, role, routePath: "/onboarding" });
}
const review = async (...args: Parameters<typeof open> | []) => {
  open(...args);
  await screen.findByRole("list", { name: "Suggested items" });
};
const date = (title: string) => screen.getByLabelText(`Expiry date of ${title}`);
const enter = (title: string, value: string) =>
  fireEvent.change(date(title), { target: { value } });
const submit = () => fireEvent.click(screen.getByRole("button", { name: /^Add/ }));
const sent = () => {
  const call = request.mock.calls.find(([path]) => path.endsWith("/apply"));
  return call && JSON.parse(call[1]!.body as string);
};

describe("choosing a template", () => {
  it("shows what each contains, and that it is not legal advice", async () => {
    open("/onboarding");
    const list = await screen.findByRole("list", { name: "Templates" });
    expect(within(list).getByText("Waste permit")).toBeInTheDocument();
    expect(screen.getByText(/not legal advice/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Choose items for Clinic" }));
    expect(await screen.findByRole("heading", { name: "Clinic", level: 1 })).toBeInTheDocument();
    expect(screen.getByText(/not legal advice/)).toBeInTheDocument();
  });

  it("asks for a location first", async () => {
    locations = [];
    open("/onboarding");
    expect(await screen.findByRole("link", { name: "Create a location" })).toBeInTheDocument();
    await screen.findByRole("list", { name: "Templates" });
    expect(screen.queryByRole("link", { name: /Choose items/ })).not.toBeInTheDocument();
  });
});

describe("reviewing a template", () => {
  it("creates only what was chosen, with its own dates", async () => {
    await review();
    expect(screen.getAllByRole("checkbox").filter((c) => (c as HTMLInputElement).checked)).toEqual(
      [],
    );
    enter("Fire certificate", "2027-03-31");
    enter("Waste permit", "2027-06-30");
    enter("Calibration", "2020-01-15");
    expect(screen.getByLabelText("Calibration")).toBeChecked(); // a date chooses it
    fireEvent.click(screen.getByLabelText("Waste permit"));
    fireEvent.change(screen.getByLabelText("Responsible person"), { target: { value: "maya" } });
    fireEvent.click(screen.getByRole("button", { name: "Add 2 items" }));
    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent("2 items were added at Main.");
    await waitFor(() => expect(status).toHaveFocus());
    expect(screen.getByRole("link", { name: "View items" })).toHaveAttribute(
      "href",
      "/items?location_id=main",
    );
    expect(sent()).toEqual({
      location_id: "main",
      responsible_user_id: "maya",
      items: [
        { template_item_id: "fire", expiry_date: "2027-03-31" },
        { template_item_id: "lab", expiry_date: "2020-01-15" },
      ],
    });
  });

  it("asks for the date of a chosen item", async () => {
    await review();
    fireEvent.click(screen.getByLabelText("Waste permit"));
    submit();
    expect(date("Waste permit")).toHaveFocus();
    expect(date("Waste permit")).toHaveAccessibleDescription("Enter the expiry date.");
    expect(date("Fire certificate")).not.toHaveAttribute("aria-invalid");
    expect(sent()).toBeUndefined();
  });

  it("does nothing when nothing is chosen", async () => {
    await review();
    submit();
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a date to choose an item.");
    expect(sent()).toBeUndefined();
  });

  it("says what the chosen location already has, and keeps the dates", async () => {
    locations = [MAIN, EAST];
    await review();
    submit();
    expect(screen.getByLabelText("Location")).toHaveFocus();
    enter("Waste permit", "2027-06-30");
    const already = "This location already has this item.";
    expect(screen.queryByText(already)).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Location"), { target: { value: "main" } });
    expect(await screen.findByText(already)).toBeInTheDocument();
    expect(screen.getByLabelText("Waste permit")).toHaveAccessibleDescription(
      expect.stringContaining(already),
    );
    fireEvent.change(screen.getByLabelText("Location"), { target: { value: "east" } });
    await waitFor(() => expect(screen.queryByText(already)).not.toBeInTheDocument());
    expect(date("Waste permit")).toHaveValue("2027-06-30");
  });

  it.each([
    ["owner", "olivia", ["olivia", "maya", "sam"]],
    ["staff", "sam", ["sam"]],
  ] as const)("offers a %s the people they may choose", async (role, user, people) => {
    await review("/onboarding?template=clinic", role, user);
    const select = screen.getByLabelText("Responsible person");
    const values = within(select).getAllByRole("option").slice(1);
    expect(values.map((o) => (o as HTMLOptionElement).value)).toEqual(people);
    expect(select).toHaveValue(user);
  });

  it("keeps everything when the plan has no room", async () => {
    apply = () =>
      Promise.reject(new ApiRequestError("Your plan allows 10 items.", 409, "PLAN_LIMIT_ITEMS"));
    await review();
    enter("Fire certificate", "2027-03-31");
    submit();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Nothing was added. Your plan allows 10 items.",
    );
    expect(date("Fire certificate")).toHaveValue("2027-03-31");
  });
});
