import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";

import { loginUser, requestPasswordReset } from "./api";
import { AuthProvider } from "./AuthProvider";
import { LoginPage } from "./LoginPage";

vi.mock("./api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./api")>()),
  loginUser: vi.fn(),
  requestPasswordReset: vi.fn(),
}));

const loginUserMock = vi.mocked(loginUser);
const requestResetMock = vi.mocked(requestPasswordReset);

function renderLogin(initialEntry: string | { pathname: string; state?: unknown } = "/login") {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <AuthProvider>
        <MemoryRouter initialEntries={[initialEntry]}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/dashboard" element={<h1>Dashboard home</h1>} />
            <Route path="/items" element={<h1>Items list</h1>} />
            <Route path="/register" element={<h1>Register page</h1>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  loginUserMock.mockReset();
  requestResetMock.mockReset();
});

describe("LoginPage", () => {
  it("renders the sign-in form, forgot password toggle, and register link", () => {
    renderLogin();
    expect(screen.getByRole("heading", { level: 1, name: "Welcome back" })).toBeInTheDocument();
    expect(screen.getByLabelText("Work email")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Forgot password?" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Create your organization" })).toHaveAttribute(
      "href",
      "/register",
    );
  });

  it("shows accessible validation errors for empty and invalid inputs", () => {
    renderLogin();
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    const email = screen.getByLabelText("Work email");
    const password = screen.getByLabelText("Password");
    expect(email).toHaveAttribute("aria-invalid", "true");
    expect(password).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Enter your work email address.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();

    fireEvent.change(email, { target: { value: "not-an-email" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(
      screen.getByText("Enter a valid email address (for example, name@company.com)."),
    ).toBeInTheDocument();
    expect(loginUserMock).not.toHaveBeenCalled();
  });

  it("toggles password visibility with aria-pressed", () => {
    renderLogin();
    const password = screen.getByLabelText("Password");
    const toggle = screen.getByRole("button", { name: "Show password" });
    expect(password).toHaveAttribute("type", "password");
    expect(toggle).toHaveAttribute("aria-pressed", "false");

    fireEvent.click(toggle);
    expect(password).toHaveAttribute("type", "text");
    expect(screen.getByRole("button", { name: "Hide password" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("signs in and redirects to the requested page or dashboard", async () => {
    loginUserMock.mockResolvedValue({ accessToken: "jwt-123", role: "admin" });
    renderLogin({
      pathname: "/login",
      state: { from: { pathname: "/items", search: "?status=expired" } },
    });

    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "owner@acme.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct-horse-99" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: "Items list" })).toBeInTheDocument();
    });
    expect(loginUserMock).toHaveBeenCalledWith({
      email: "owner@acme.com",
      password: "correct-horse-99",
    });
  });

  it("shows a generic alert and request id on invalid credentials", async () => {
    loginUserMock.mockRejectedValue(
      new ApiRequestError("Bad credentials", 401, "AUTH_INVALID_CREDENTIALS", "req-401"),
    );
    renderLogin();

    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "user@acme.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong-pass" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Incorrect email or password. Please try again.");
    expect(alert).toHaveTextContent("req-401");
  });

  it("shows a helpful message when the account is locked or the API returns 501", async () => {
    loginUserMock.mockRejectedValueOnce(
      new ApiRequestError("Locked", 423, "AUTH_ACCOUNT_LOCKED", "req-423"),
    );
    renderLogin();

    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "user@acme.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong-pass" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/temporarily locked/i);

    loginUserMock.mockRejectedValueOnce(
      new ApiRequestError("Request failed (501)", 501, "UNKNOWN"),
    );
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/not yet enabled on the server/i);
  });

  it("supports the forgot-password request flow and returns to sign in", async () => {
    requestResetMock.mockResolvedValue();
    renderLogin();

    fireEvent.change(screen.getByLabelText("Work email"), { target: { value: "alex@acme.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Forgot password?" }));

    expect(
      screen.getByRole("heading", { level: 1, name: "Reset your password" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Work email")).toHaveValue("alex@acme.com");

    fireEvent.click(screen.getByRole("button", { name: "Send reset link" }));
    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent(/alex@acme.com/);
    expect(status).toHaveTextContent(/30 minutes/);
    expect(requestResetMock).toHaveBeenCalledWith("alex@acme.com");

    fireEvent.click(screen.getByRole("button", { name: "Back to sign in" }));
    expect(screen.getByRole("heading", { level: 1, name: "Welcome back" })).toBeInTheDocument();
  });

  it("opens forgot-password view via query param and offers inline reset when locked", async () => {
    renderLogin("/login?view=forgot&email=locked@acme.com");
    expect(
      screen.getByRole("heading", { level: 1, name: "Reset your password" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Work email")).toHaveValue("locked@acme.com");

    fireEvent.click(screen.getByRole("button", { name: "Back to sign in" }));
    loginUserMock.mockRejectedValueOnce(
      new ApiRequestError("Locked", 423, "AUTH_ACCOUNT_LOCKED", "req-lock"),
    );
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong-pass" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/temporarily locked/i);
    fireEvent.click(screen.getByRole("button", { name: "Reset password now" }));
    expect(
      screen.getByRole("heading", { level: 1, name: "Reset your password" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Work email")).toHaveValue("locked@acme.com");
  });

  it("shows password reset confirmation banner when returning from reset page", () => {
    renderLogin({ pathname: "/login", state: { passwordReset: true } });
    expect(screen.getByRole("status")).toHaveTextContent("Your password has been updated");
    expect(screen.getByRole("link", { name: "Create account" })).toHaveAttribute(
      "href",
      "/register",
    );
  });
});
