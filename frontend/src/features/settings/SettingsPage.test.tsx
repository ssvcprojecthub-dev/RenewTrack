import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { apiRequest, type OrgInfo } from "@/api/workspace";
import { AuthProvider } from "@/features/auth/AuthProvider";
import { renderPage } from "@/test/render";

import { SettingsPage } from "./SettingsPage";

vi.mock("@/api/workspace", () => ({ apiRequest: vi.fn() }));
const request = vi.mocked(apiRequest);

const ORG: OrgInfo = {
  id: "org-1",
  name: "Sunrise Clinic",
  plan: "free",
  default_timezone: "UTC",
  status_thresholds: { expiring_7: 7, expiring_30: 30, expiring_90: 90 },
  created_at: "2026-12-01T00:00:00Z",
};

const RULE = {
  offsets_days: [30, 7],
  overdue_repeat_days: 3,
  escalate_owner_after_days: 7,
};

function renderWithSpy() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const invalidateSpy = vi.spyOn(client, "invalidateQueries");
  const view = render(
    <QueryClientProvider client={client}>
      <AuthProvider initialState={{ token: "test-token", role: "owner" }}>
        <MemoryRouter>
          <SettingsPage />
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
  return { client, invalidateSpy, ...view };
}

beforeEach(() => {
  request.mockReset().mockImplementation((url) => {
    if (url.endsWith("/reminders")) return Promise.resolve(RULE);
    return Promise.resolve(ORG);
  });
});

describe("SettingsPage organization settings (RT-326)", () => {
  it("shows loading state then populates name, default time zone, thresholds, and plan", async () => {
    let resolveOrg!: (value: OrgInfo) => void;
    request.mockImplementation((url) => {
      if (url.endsWith("/reminders")) return Promise.resolve(RULE);
      return new Promise<OrgInfo>((resolve) => {
        resolveOrg = resolve;
      });
    });

    renderPage(<SettingsPage />);
    expect(screen.getByText("Loading organization settings…")).toHaveAttribute("aria-busy", "true");

    resolveOrg({
      ...ORG,
      default_timezone: "Asia/Kolkata",
      status_thresholds: { expiring_7: 10, expiring_30: 45, expiring_90: 120 },
    });

    expect(await screen.findByLabelText("Organization name")).toHaveValue("Sunrise Clinic");
    expect(screen.getByLabelText("Default time zone")).toHaveValue("Asia/Kolkata");
    expect(screen.getByLabelText("Urgent window (days)")).toHaveValue("10");
    expect(screen.getByLabelText("Soon window (days)")).toHaveValue("45");
    expect(screen.getByLabelText("Early window (days)")).toHaveValue("120");
    expect(screen.getByText(/Plan:/)).toHaveTextContent("Plan: free");
    expect(screen.getByRole("heading", { name: "Default reminder schedule" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Change password" })).toBeInTheDocument();
  });

  it("shows an error with retry when loading organization settings fails", async () => {
    request.mockImplementation((url) => {
      if (url.endsWith("/reminders")) return Promise.resolve(RULE);
      return Promise.reject(
        new ApiRequestError("Could not load organization.", 500, "INTERNAL_ERROR", "req-org-1"),
      );
    });

    renderPage(<SettingsPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load organization.");
    expect(screen.getByText("req-org-1")).toBeInTheDocument();

    request.mockImplementation((url) => Promise.resolve(url.endsWith("/reminders") ? RULE : ORG));
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByLabelText("Organization name")).toHaveValue("Sunrise Clinic");
  });

  it("saves updated name, time zone, and thresholds and invalidates org, dashboard, and items", async () => {
    request.mockImplementation((url, init) => {
      if (init?.method === "PATCH" && url === "/api/v1/org") {
        return Promise.resolve({
          ...ORG,
          ...JSON.parse(String(init.body)),
        });
      }
      if (url.endsWith("/reminders")) return Promise.resolve(RULE);
      return Promise.resolve(ORG);
    });

    const { invalidateSpy } = renderWithSpy();
    const nameInput = await screen.findByLabelText("Organization name");
    fireEvent.change(nameInput, { target: { value: "  Harbour Clinic  " } });
    fireEvent.change(screen.getByLabelText("Default time zone"), {
      target: { value: "Asia/Kolkata" },
    });
    fireEvent.change(screen.getByLabelText("Urgent window (days)"), { target: { value: "10" } });
    fireEvent.change(screen.getByLabelText("Soon window (days)"), { target: { value: "45" } });
    fireEvent.change(screen.getByLabelText("Early window (days)"), { target: { value: "120" } });

    fireEvent.click(screen.getByRole("button", { name: "Save organization" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Organization settings saved.");
    const patchCall = request.mock.calls.find(
      ([url, init]) => url === "/api/v1/org" && init?.method === "PATCH",
    );
    expect(patchCall).toBeDefined();
    expect(JSON.parse(String(patchCall![1]!.body))).toEqual({
      name: "Harbour Clinic",
      default_timezone: "Asia/Kolkata",
      status_thresholds: {
        expiring_7: 10,
        expiring_30: 45,
        expiring_90: 120,
      },
    });
    await waitFor(() => {
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["org"] });
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["dashboard"] });
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["items"] });
    });
  });

  it("validates organization name and thresholds accessibly before calling the API", async () => {
    renderPage(<SettingsPage />);
    const nameInput = await screen.findByLabelText("Organization name");
    const urgentInput = screen.getByLabelText("Urgent window (days)");
    const soonInput = screen.getByLabelText("Soon window (days)");
    const earlyInput = screen.getByLabelText("Early window (days)");

    fireEvent.change(nameInput, { target: { value: " A " } });
    fireEvent.change(soonInput, { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "Save organization" }));

    expect(nameInput).toHaveFocus();
    expect(nameInput).toHaveAttribute("aria-invalid", "true");
    expect(nameInput).toHaveAccessibleDescription(/2 to 200 characters/);
    expect(soonInput).toHaveAttribute("aria-invalid", "true");
    expect(soonInput).toHaveAccessibleDescription(/Must be greater than the urgent window/);
    expect(
      request.mock.calls.some(([url, init]) => url === "/api/v1/org" && init?.method === "PATCH"),
    ).toBe(false);

    // Fix name & soon, test early <= soon and non-integer urgent
    fireEvent.change(nameInput, { target: { value: "Sunrise Clinic" } });
    fireEvent.change(urgentInput, { target: { value: "366" } });
    fireEvent.change(soonInput, { target: { value: "30" } });
    fireEvent.change(earlyInput, { target: { value: "25" } });
    fireEvent.click(screen.getByRole("button", { name: "Save organization" }));

    expect(urgentInput).toHaveFocus();
    expect(urgentInput).toHaveAttribute("aria-invalid", "true");
    expect(urgentInput).toHaveAccessibleDescription(/0 to 365/);
    expect(earlyInput).toHaveAttribute("aria-invalid", "true");
    expect(earlyInput).toHaveAccessibleDescription(/Must be greater than the soon window/);
    expect(
      request.mock.calls.some(([url, init]) => url === "/api/v1/org" && init?.method === "PATCH"),
    ).toBe(false);
  });

  it("keeps entered values and shows an alert when saving organization settings fails", async () => {
    request.mockImplementation((url, init) => {
      if (init?.method === "PATCH" && url === "/api/v1/org") {
        return Promise.reject(
          new ApiRequestError("Only owners can update settings.", 403, "PERMISSION_DENIED", "r-1"),
        );
      }
      if (url.endsWith("/reminders")) return Promise.resolve(RULE);
      return Promise.resolve(ORG);
    });

    renderPage(<SettingsPage />);
    const nameInput = await screen.findByLabelText("Organization name");
    fireEvent.change(nameInput, { target: { value: "New Clinic Name" } });
    fireEvent.click(screen.getByRole("button", { name: "Save organization" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Only owners can update settings.");
    expect(nameInput).toHaveValue("New Clinic Name");
  });
});
