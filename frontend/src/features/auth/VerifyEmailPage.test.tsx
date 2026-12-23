import { fireEvent, screen } from "@testing-library/react";
import { useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { renderPage } from "@/test/render";

import { loginUser, registerUser, resendVerification, verifyEmail } from "./api";
import { LoginPage } from "./LoginPage";
import { RegisterPage } from "./RegisterPage";
import { VerifyEmailPage } from "./VerifyEmailPage";

vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  resendVerification: vi.fn(),
  verifyEmail: vi.fn(),
}));

const EMAIL = "asha@example.com";
const verifyRoute = [{ path: "/verify-email", element: <VerifyEmailPage /> }];
const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

beforeEach(() => {
  for (const fn of [loginUser, registerUser, resendVerification, verifyEmail]) {
    vi.mocked(fn).mockReset();
  }
});

describe("VerifyEmailPage", () => {
  it("confirms only when asked, then leads to sign-in and onboarding", async () => {
    vi.mocked(verifyEmail).mockResolvedValue(undefined);
    const Login = () => <p>from: {JSON.stringify(useLocation().state)}</p>;
    renderPage(<VerifyEmailPage />, {
      path: "/verify-email?token=tok",
      routes: [{ path: "/login", element: <Login /> }],
    });
    expect(verifyEmail).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Confirm email" }));
    expect(await screen.findByRole("heading", { name: "Email confirmed" })).toBeInTheDocument();
    expect(verifyEmail).toHaveBeenCalledWith("tok");
    fireEvent.click(screen.getByRole("link", { name: "Sign in" }));
    expect(screen.getByText(/\/onboarding/)).toBeInTheDocument();
  });

  it("explains a link that no longer works", async () => {
    vi.mocked(verifyEmail).mockRejectedValue(
      new ApiRequestError("This link is invalid or has expired.", 400, "AUTH_TOKEN_EXPIRED"),
    );
    renderPage(<VerifyEmailPage />, { path: "/verify-email?token=old" });
    fireEvent.click(screen.getByRole("button", { name: "Confirm email" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("invalid or has expired");
  });

  it("has nothing to resend when opened directly", () => {
    renderPage(<VerifyEmailPage />, { path: "/verify-email" });
    expect(screen.getByRole("heading", { name: "Check your inbox" })).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});

describe("getting to the confirmation step", () => {
  it("shows where the link went after signing up, and can send it again", async () => {
    vi.mocked(registerUser).mockResolvedValue({ email: EMAIL });
    vi.mocked(resendVerification).mockResolvedValue(undefined);
    renderPage(<RegisterPage />, { path: "/register", routes: verifyRoute });
    type("Organization name", "Acme Clinic");
    type("Your name", "Asha Rao");
    type("Work email", EMAIL);
    type("Password", "Example-pass-1");
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText(EMAIL)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Send the link again" }));
    expect(await screen.findByRole("status")).toHaveTextContent("new link");
    expect(resendVerification).toHaveBeenCalledWith(EMAIL);
  });

  it("sends an unconfirmed user there from sign-in", async () => {
    vi.mocked(loginUser).mockRejectedValue(
      new ApiRequestError("Please verify", 403, "AUTH_EMAIL_NOT_VERIFIED"),
    );
    renderPage(<LoginPage />, { path: "/login", routes: verifyRoute });
    type("Work email", EMAIL);
    type("Password", "Example-pass-1");
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Check your inbox" })).toBeInTheDocument();
    expect(screen.getByText(EMAIL)).toBeInTheDocument();
  });
});
