import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiRequest } from "@/api/workspace";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { renderPage } from "@/test/render";

import { EmailPreference } from "./EmailPreference";
import { ItemReminders } from "./ItemReminders";
import { parseDays } from "./ReminderScheduleForm";

vi.mock("@/api/workspace", () => ({ apiRequest: vi.fn() }));
const request = vi.mocked(apiRequest);

const RULE = { offsets_days: [30, 7], overdue_repeat_days: 3, escalate_owner_after_days: 7 };
const sent = () =>
  request.mock.calls.flatMap(([url, init]) =>
    init?.method ? [[init.method, url, init.body ? JSON.parse(String(init.body)) : null]] : [],
  );

beforeEach(() => {
  request.mockReset();
});

describe("parseDays", () => {
  it.each([
    ["7, 30,30 , 1", [30, 7, 1]],
    ["30,", [30]],
    ["", null],
    ["30, abc", null],
    ["30,,7", null],
    ["0", null],
    ["-7", null],
    ["7.5", null],
    ["366", null],
    ["1,2,3,4,5,6,7,8,9,10,11", null],
  ])("%j → %j", (text, days) => {
    expect(parseDays(text)).toEqual(days);
  });
});

describe("the organization's schedule", () => {
  beforeEach(() => {
    request.mockImplementation((url) =>
      Promise.resolve(url.endsWith("/reminders") ? RULE : { name: "Clinic", plan: "free" }),
    );
  });

  it("is saved sorted, and confirmed", async () => {
    renderPage(<SettingsPage />);
    fireEvent.change(await screen.findByLabelText(/Days before expiry/), {
      target: { value: "5, 45" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save reminder defaults" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Reminder schedule saved.");
    expect(sent()).toEqual([
      ["PATCH", "/api/v1/settings/reminders", { ...RULE, offsets_days: [45, 5] }],
    ]);
  });

  it("is not saved with a mistake in it", async () => {
    renderPage(<SettingsPage />);
    const days = await screen.findByLabelText(/Days before expiry/);
    fireEvent.change(days, { target: { value: "30, soon" } });
    fireEvent.change(screen.getByLabelText(/Repeat overdue/), { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: "Save reminder defaults" }));
    expect(days).toHaveFocus();
    expect(days).toHaveAccessibleDescription(/numbers from 1 to 365/);
    expect(screen.getByText("Enter a number from 1 to 30.")).toBeInTheDocument();
    expect(sent()).toEqual([]);
  });
});

describe("an item's schedule", () => {
  it("can be changed and reset", async () => {
    request.mockResolvedValueOnce({ ...RULE, custom: false });
    renderPage(<ItemReminders itemId="i" canEdit />);
    expect(await screen.findByText(/follows the organization's/)).toBeInTheDocument();
    expect(screen.getByText(/30, 7 days before/)).toBeInTheDocument();
    expect(screen.getByText(/the owners 7 days after it expires/)).toBeInTheDocument();

    request.mockResolvedValueOnce({ ...RULE, offsets_days: [10], custom: true });
    fireEvent.click(screen.getByRole("button", { name: "Change for this item" }));
    fireEvent.change(screen.getByLabelText(/Days before expiry/), { target: { value: "10" } });
    fireEvent.click(screen.getByRole("button", { name: "Save schedule" }));
    expect(await screen.findByText(/has its own reminder schedule/)).toBeInTheDocument();

    request.mockResolvedValueOnce({ ...RULE, custom: false });
    fireEvent.click(screen.getByRole("button", { name: "Use the organization's schedule" }));
    expect(await screen.findByText(/follows the organization's/)).toBeInTheDocument();
    const url = "/api/v1/items/i/reminder-rule";
    expect(sent()).toEqual([
      ["PATCH", url, { ...RULE, offsets_days: [10] }],
      ["DELETE", url, null],
    ]);
  });

  it("keeps what was typed when saving fails", async () => {
    request.mockResolvedValueOnce({ ...RULE, custom: false });
    renderPage(<ItemReminders itemId="i" canEdit />);
    fireEvent.click(await screen.findByRole("button", { name: "Change for this item" }));
    fireEvent.change(screen.getByLabelText(/Days before expiry/), { target: { value: "10" } });
    request.mockRejectedValueOnce(new Error("No connection"));
    fireEvent.click(screen.getByRole("button", { name: "Save schedule" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No connection");
    expect(screen.getByLabelText(/Days before expiry/)).toHaveValue("10");
  });

  it("can only be read by people who may not edit the item", async () => {
    request.mockResolvedValueOnce({ ...RULE, custom: true });
    renderPage(<ItemReminders itemId="i" canEdit={false} />);
    expect(await screen.findByText(/has its own reminder schedule/)).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});

describe("the email preference", () => {
  it("turns early reminders off", async () => {
    request.mockResolvedValueOnce({ email_opt_out_noncritical: false });
    renderPage(<EmailPreference />);
    const box = await screen.findByRole("checkbox", { name: /more than 30 days/ });
    expect(box).toBeChecked();
    request.mockResolvedValueOnce({ email_opt_out_noncritical: true });
    fireEvent.click(box);
    await waitFor(() => expect(box).toBeEnabled());
    expect(box).not.toBeChecked();
    expect(sent()).toEqual([["PATCH", "/api/v1/org/me", { email_opt_out_noncritical: true }]]);
  });

  it("goes back when it could not be saved", async () => {
    request.mockResolvedValueOnce({ email_opt_out_noncritical: false });
    renderPage(<EmailPreference />);
    const box = await screen.findByRole("checkbox");
    request.mockRejectedValueOnce(new Error("No connection"));
    fireEvent.click(box);
    expect(await screen.findByRole("alert")).toHaveTextContent("Not saved. No connection");
    expect(box).toBeChecked();
  });
});
