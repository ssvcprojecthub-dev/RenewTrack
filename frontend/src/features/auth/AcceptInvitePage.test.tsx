import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { renderPage } from "@/test/render";

import { AcceptInvitePage } from "./AcceptInvitePage";
import { acceptInvite, previewInvite } from "./api";
import { useAuth } from "./AuthProvider";

vi.mock("./api", () => ({ acceptInvite: vi.fn(), previewInvite: vi.fn() }));

const GOOD = "Example-pass-1";

function Landed() {
  return <p>Dashboard for {useAuth().role}</p>;
}
const open = (path = "/accept-invite?token=tok") =>
  renderPage(<AcceptInvitePage />, {
    path,
    routes: [{ path: "/dashboard", element: <Landed /> }],
  });

beforeEach(() => {
  vi.mocked(acceptInvite).mockReset();
  vi.mocked(previewInvite).mockReset().mockResolvedValue({
    organization_name: "Acme Clinic",
    email: "mia@example.com",
    role: "manager",
  });
});

describe("AcceptInvitePage", () => {
  it("creates the account and opens the invited role's dashboard", async () => {
    vi.mocked(acceptInvite).mockResolvedValue({ accessToken: "new", role: "manager" });
    open();
    expect(await screen.findByRole("heading", { name: "Join Acme Clinic" })).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveValue("mia@example.com");

    fireEvent.change(screen.getByLabelText("Your name"), { target: { value: " Mia " } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "weak" } });
    fireEvent.click(screen.getByRole("button", { name: "Join" }));
    expect(screen.getByRole("alert")).toHaveTextContent("at least 10 characters");
    expect(acceptInvite).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText("Password"), { target: { value: GOOD } });
    fireEvent.click(screen.getByRole("button", { name: "Join" }));
    expect(await screen.findByText("Dashboard for manager")).toBeInTheDocument();
    expect(acceptInvite).toHaveBeenCalledWith({ token: "tok", name: "Mia", password: GOOD });
  });

  it("explains an expired link and hides the form", async () => {
    vi.mocked(previewInvite).mockRejectedValue(
      new ApiRequestError("This invitation has expired.", 410, "INVITE_EXPIRED"),
    );
    open();
    expect(await screen.findByRole("alert")).toHaveTextContent("has expired");
    expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to sign in" })).toBeInTheDocument();
  });

  it("does not call the API without a token", () => {
    open("/accept-invite");
    expect(screen.getByRole("alert")).toHaveTextContent("incomplete");
    expect(previewInvite).not.toHaveBeenCalled();
  });
});
