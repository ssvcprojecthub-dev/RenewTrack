import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { apiRequest } from "@/api/workspace";
import { renderPage } from "@/test/render";

import { ResetPasswordPage } from "./ResetPasswordPage";

vi.mock("@/api/workspace", () => ({ apiRequest: vi.fn() }));
const request = vi.mocked(apiRequest);

const open = (path = "/reset-password?token=tok-1") =>
  renderPage(<ResetPasswordPage />, { path, routePath: "/reset-password", signedIn: false });

function choose(password: string) {
  fireEvent.change(screen.getByLabelText("New password"), { target: { value: password } });
  fireEvent.click(screen.getByRole("button", { name: "Update password" }));
}

beforeEach(() => request.mockReset());

describe("ResetPasswordPage", () => {
  it("sends the new password with the link's token, then leads to sign-in", async () => {
    request.mockResolvedValue(undefined);
    open();
    choose("New-Passw0rd");
    expect(await screen.findByRole("status")).toHaveTextContent("Your password has been updated");
    const [path, init] = request.mock.calls[0]!;
    expect(path).toBe("/api/v1/auth/password-reset/confirm");
    expect(JSON.parse(init!.body as string)).toEqual({
      token: "tok-1",
      new_password: "New-Passw0rd",
    });
    expect(screen.getByRole("link", { name: "Back to sign in" })).toHaveAttribute("href", "/login");
    expect(screen.queryByLabelText("New password")).not.toBeInTheDocument();
  });

  it.each([
    ["/reset-password", "New-Passw0rd", "Please request a new reset link"],
    ["/reset-password?token=tok-1", "Sh0rt!", "at least 10 characters"],
    ["/reset-password?token=tok-1", "onlylowercase", "at least 3 of"],
  ])("explains what is missing without asking the server (%s)", (path, password, message) => {
    open(path);
    choose(password);
    expect(screen.getByRole("alert")).toHaveTextContent(message);
    expect(request).not.toHaveBeenCalled();
  });

  it("links to request a new reset link when token is missing or expired", async () => {
    const first = open("/reset-password");
    choose("New-Passw0rd");
    expect(screen.getByRole("link", { name: "Request a new reset link" })).toHaveAttribute(
      "href",
      "/login?view=forgot",
    );
    first.unmount();

    request.mockRejectedValueOnce(
      new ApiRequestError(
        "This password reset link is invalid or has expired.",
        400,
        "AUTH_TOKEN_EXPIRED",
        "req-exp",
      ),
    );
    open();
    choose("New-Passw0rd");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("req-exp");
    expect(screen.getByRole("link", { name: "Request a new reset link" })).toHaveAttribute(
      "href",
      "/login?view=forgot",
    );
  });

  it("shows why the server refused, and lets the user try again", async () => {
    request.mockRejectedValueOnce(
      new ApiRequestError("This password reset link is invalid or has expired.", 400, "X"),
    );
    open();
    choose("New-Passw0rd");
    expect(await screen.findByRole("alert")).toHaveTextContent("invalid or has expired");
    request.mockResolvedValue(undefined);
    choose("New-Passw0rd");
    expect(await screen.findByRole("status")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("can show the password", () => {
    open();
    expect(screen.getByLabelText("New password")).toHaveAttribute("type", "password");
    fireEvent.click(screen.getByRole("button", { name: "Show password" }));
    expect(screen.getByLabelText("New password")).toHaveAttribute("type", "text");
  });
});
