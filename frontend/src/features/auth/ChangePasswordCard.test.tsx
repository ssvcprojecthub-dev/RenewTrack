import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { renderPage } from "@/test/render";

import { changePassword } from "./api";
import { ChangePasswordCard } from "./ChangePasswordCard";

vi.mock("./api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./api")>()),
  changePassword: vi.fn(),
}));

const changePasswordMock = vi.mocked(changePassword);

beforeEach(() => {
  changePasswordMock.mockReset();
});

describe("ChangePasswordCard", () => {
  it("validates current password, strength policy, reuse, and confirmation locally", () => {
    renderPage(<ChangePasswordCard />);
    fireEvent.click(screen.getByRole("button", { name: "Update password" }));
    expect(screen.getByText("Enter your current password.")).toBeInTheDocument();
    expect(screen.getByText("New password must be at least 10 characters.")).toBeInTheDocument();
    expect(screen.getByText("Confirm your new password.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Current password"), {
      target: { value: "Old-Passw0rd" },
    });
    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "onlylowercase" } });
    fireEvent.click(screen.getByRole("button", { name: "Update password" }));
    expect(screen.getByText(/Use at least 10 characters with 3 of/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "Old-Passw0rd" } });
    fireEvent.click(screen.getByRole("button", { name: "Update password" }));
    expect(
      screen.getByText("New password must differ from your current password."),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "New-Passw0rd!" } });
    fireEvent.change(screen.getByLabelText("Confirm new password"), {
      target: { value: "Different-Passw0rd!" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Update password" }));
    expect(screen.getByText("Passwords do not match.")).toBeInTheDocument();
    expect(changePasswordMock).not.toHaveBeenCalled();
  });

  it("updates the password against the backend and resets the form", async () => {
    changePasswordMock.mockResolvedValue({ accessToken: "rotated-jwt", role: "owner" });
    renderPage(<ChangePasswordCard />);

    fireEvent.change(screen.getByLabelText("Current password"), {
      target: { value: "Old-Passw0rd" },
    });
    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "New-Passw0rd!" } });
    fireEvent.change(screen.getByLabelText("Confirm new password"), {
      target: { value: "New-Passw0rd!" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Update password" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Your password has been updated");
    expect(changePasswordMock).toHaveBeenCalledWith({
      current_password: "Old-Passw0rd",
      new_password: "New-Passw0rd!",
    });
    await waitFor(() => {
      expect(screen.getByLabelText("Current password")).toHaveValue("");
      expect(screen.getByLabelText("New password")).toHaveValue("");
      expect(screen.getByLabelText("Confirm new password")).toHaveValue("");
    });
  });

  it("shows a specific error with request id when the current password is rejected", async () => {
    changePasswordMock.mockRejectedValueOnce(
      new ApiRequestError(
        "Current password is incorrect",
        401,
        "AUTH_INVALID_CREDENTIALS",
        "req-pwd-1",
      ),
    );
    renderPage(<ChangePasswordCard />);

    fireEvent.change(screen.getByLabelText("Current password"), {
      target: { value: "Wrong-Passw0rd" },
    });
    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "New-Passw0rd!" } });
    fireEvent.change(screen.getByLabelText("Confirm new password"), {
      target: { value: "New-Passw0rd!" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Update password" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Current password is incorrect");
    expect(alert).toHaveTextContent("req-pwd-1");
  });
});
