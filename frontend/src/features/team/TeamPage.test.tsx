import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiRequest } from "@/api/workspace";
import { renderPage } from "@/test/render";

import { TeamPage } from "./TeamPage";

vi.mock("@/api/workspace", () => ({ apiRequest: vi.fn() }));

const DAY = 86_400_000;
const invite = (id: string, email: string, role: string, days: number, extra = {}) => ({
  id,
  email,
  role,
  location_ids: [],
  expires_at: new Date(Date.now() + days * DAY).toISOString(),
  accepted_at: null,
  revoked_at: null,
  created_at: new Date().toISOString(),
  ...extra,
});

let locations: { id: string; name: string }[];

beforeEach(() => {
  // jsdom has no modal dialogs.
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  locations = [
    { id: "loc-1", name: "Main" },
    { id: "loc-2", name: "Annex" },
  ];
  vi.mocked(apiRequest)
    .mockReset()
    .mockImplementation((path, init) => {
      if (init?.method === "POST") {
        const email = path.endsWith("/resend") ? "late@example.com" : "new@example.com";
        return Promise.resolve(invite("new", email, "staff", 7));
      }
      if (init?.method === "DELETE") return Promise.resolve(undefined);
      if (path.endsWith("/members")) return Promise.resolve([]);
      if (path.endsWith("/locations")) return Promise.resolve(locations);
      return Promise.resolve([
        invite("a", "admin@example.com", "admin", 3),
        invite("b", "late@example.com", "staff", -1),
        invite("c", "joined@example.com", "staff", 3, { accepted_at: "2026-12-01T00:00:00Z" }),
      ]);
    });
});

const calls = (method: string) =>
  vi.mocked(apiRequest).mock.calls.filter(([, init]) => init?.method === method);

async function openDialog() {
  fireEvent.click(screen.getByRole("button", { name: "Invite someone" }));
  return within(await screen.findByRole("dialog", { name: "Invite someone" }));
}

describe("TeamPage invitations", () => {
  it("requires a location, then sends the invitation", async () => {
    renderPage(<TeamPage />);
    const dialog = await openDialog();
    const main = await dialog.findByLabelText("Main");
    fireEvent.change(dialog.getByLabelText("Email"), { target: { value: "new@example.com" } });
    fireEvent.click(dialog.getByRole("button", { name: "Send invitation" }));
    expect(dialog.getByRole("alert")).toHaveTextContent("at least one location");
    expect(calls("POST")).toHaveLength(0);

    fireEvent.click(main);
    fireEvent.click(dialog.getByRole("button", { name: "Send invitation" }));
    expect(await screen.findByRole("status")).toHaveTextContent("sent to new@example.com");
    expect(JSON.parse(calls("POST")[0]![1]!.body as string)).toEqual({
      email: "new@example.com",
      role: "staff",
      location_ids: ["loc-1"],
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("picks the only location, and needs none for an admin", async () => {
    locations = [{ id: "loc-1", name: "Main" }];
    renderPage(<TeamPage />);
    const dialog = await openDialog();
    expect(await dialog.findByLabelText("Main")).toBeChecked();
    fireEvent.change(dialog.getByLabelText("Role"), { target: { value: "admin" } });
    expect(dialog.queryByLabelText("Main")).not.toBeInTheDocument();
  });

  it("lists open invitations and can resend and revoke them", async () => {
    renderPage(<TeamPage />);
    expect(await screen.findByText(/^Expired/)).toBeInTheDocument();
    expect(screen.queryByText("joined@example.com")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Resend invitation to late@example.com" }));
    expect(await screen.findByRole("status")).toHaveTextContent("New invitation sent");
    expect(calls("POST")[0]![0]).toBe("/api/v1/org/invites/b/resend");

    const revoke = screen.getByRole("button", { name: "Revoke invitation to admin@example.com" });
    await waitFor(() => expect(revoke).toBeEnabled());
    fireEvent.click(revoke);
    await waitFor(() => expect(calls("DELETE")[0]?.[0]).toBe("/api/v1/org/invites/a"));
  });

  it("offers an admin only the roles they may grant", async () => {
    renderPage(<TeamPage />, { role: "admin" });
    await screen.findByText("admin@example.com");
    expect(
      screen.queryByRole("button", { name: "Resend invitation to admin@example.com" }),
    ).not.toBeInTheDocument();
    const dialog = await openDialog();
    expect(dialog.getAllByRole("option").map((o) => o.textContent)).toEqual([
      "manager",
      "staff",
      "viewer",
    ]);
  });
});
