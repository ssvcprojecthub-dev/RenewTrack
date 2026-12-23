import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { apiRequest } from "@/api/workspace";
import { timezoneGroups } from "@/lib/timezones";
import { renderPage } from "@/test/render";

import { LocationsPage } from "./LocationsPage";

vi.mock("@/api/workspace", () => ({ apiRequest: vi.fn() }));

const MAIN = {
  id: "loc-1",
  name: "Main Clinic",
  address: "1 High Street",
  timezone: "Asia/Kolkata",
  manager_membership_id: null,
  created_at: "2026-12-01T00:00:00Z",
};

beforeEach(() => {
  // jsdom has no modal dialogs.
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  vi.mocked(apiRequest)
    .mockReset()
    .mockImplementation((_path, init) => {
      if (!init?.method) return Promise.resolve([MAIN]);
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
    fireEvent.change(dialog.getByLabelText("Address (optional)"), { target: { value: "" } });
    fireEvent.click(dialog.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Main Clinic was saved");
    expect(sent("PATCH")).toEqual({
      path: "/api/v1/locations/loc-1",
      body: { name: "Main Clinic", address: null, timezone: "Asia/Kolkata" },
    });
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
