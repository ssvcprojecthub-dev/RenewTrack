import { fireEvent, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "@/api/errors";
import { uploadDocument } from "@/features/documents/upload";
import { fetchMe } from "@/features/auth/fetchMe";
import { renderPage } from "@/test/render";

import { fetchItem, renewItem } from "./fetchItems";
import { RenewItemPage } from "./RenewItemPage";
import type { ItemDetail } from "./types";

vi.mock("@/features/auth/fetchMe", () => ({ fetchMe: vi.fn() }));
vi.mock("./fetchItems", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./fetchItems")>()),
  fetchItem: vi.fn(),
  renewItem: vi.fn(),
}));
vi.mock("@/features/documents/upload", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/features/documents/upload")>()),
  uploadDocument: vi.fn(),
}));
const uploadMock = vi.mocked(uploadDocument);
const fetchItemMock = vi.mocked(fetchItem);
const renewItemMock = vi.mocked(renewItem);

const ITEM: ItemDetail = {
  id: "item-1",
  title: "Fire Safety Certificate",
  location_id: "loc",
  category_id: "cat",
  responsible_user_id: "user",
  expiry_date: "2027-03-31",
  cycle_type: "yearly",
  status: "expiring_7",
  days_until_expiry: 3,
  issuing_authority: null,
  reference_number: null,
  tags: [],
  archived: false,
};

function open(role: "owner" | "viewer" = "owner", item: ItemDetail = ITEM) {
  fetchItemMock.mockResolvedValue(item);
  renderPage(<RenewItemPage />, {
    path: "/items/item-1/renew",
    routePath: "/items/:itemId/renew",
    role,
    routes: [{ path: "/items/:itemId", element: <p>Item detail page</p> }],
  });
}

const next = () => fireEvent.click(screen.getByRole("button", { name: /^(Next|Skip)$/ }));

// Braces matter: a function returned from beforeEach is run as a teardown.
beforeEach(() => {
  fetchItemMock.mockReset();
  vi.mocked(fetchMe).mockResolvedValue({
    user_id: "user-1",
    name: "Asha",
    organization_name: "Clinic",
    role: "owner",
    location_ids: ["loc"],
  });
  renewItemMock.mockReset();
  uploadMock.mockReset();
});

describe("RenewItemPage", () => {
  it("suggests the next expiry from the renewal period", async () => {
    open();
    const date = await screen.findByLabelText(/New expiry date/);
    expect(date).toHaveValue("2028-03-31");
    expect(screen.getByRole("combobox", { name: "Renewal period" })).toHaveValue("yearly");

    fireEvent.change(screen.getByRole("combobox", { name: "Renewal period" }), {
      target: { value: "quarterly" },
    });
    expect(date).toHaveValue("2027-06-30"); // sticky end of month
  });

  it("shows the current step in the progress list", async () => {
    open();
    await screen.findByLabelText(/New expiry date/);
    const steps = within(screen.getByRole("list", { name: "Progress" })).getAllByRole("listitem");
    expect(steps[0]).toHaveAttribute("aria-current", "step");
    expect(screen.getByRole("heading", { name: "Step 1 of 3: Details" })).toBeInTheDocument();
  });

  it("rejects a new expiry that is not after the current one", async () => {
    open();
    const date = await screen.findByLabelText(/New expiry date/);
    fireEvent.change(date, { target: { value: "2027-03-31" } });
    next();
    expect(date).toHaveAttribute("aria-invalid", "true");
    expect(date).toHaveAccessibleDescription(/Must be after the current expiry date/);
    expect(date).toHaveFocus();
    expect(screen.getByRole("heading", { name: "Step 1 of 3: Details" })).toBeInTheDocument();
  });

  it("accepts an earlier date only when the recorded one was wrong", async () => {
    renewItemMock.mockResolvedValue({ ...ITEM, expiry_date: "2027-03-13" });
    open();
    const date = await screen.findByLabelText(/New expiry date/);
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    fireEvent.change(date, { target: { value: "2027-03-12" } });
    next();
    expect(date).toHaveAttribute("aria-invalid", "true");
    fireEvent.click(screen.getByRole("checkbox", { name: /12 Mar 2027.*31 Mar 2027, was wrong/ }));
    expect(date).not.toHaveAttribute("aria-invalid");

    fireEvent.change(date, { target: { value: "2027-03-13" } }); // another date, asked again
    expect(screen.getByRole("checkbox")).not.toBeChecked();
    fireEvent.click(screen.getByRole("checkbox"));
    next();
    next();
    fireEvent.click(screen.getByRole("button", { name: "Confirm renewal" }));
    expect(await screen.findByText("Item detail page")).toBeInTheDocument();
    expect(renewItemMock).toHaveBeenCalledWith(
      "item-1",
      { new_expiry_date: "2027-03-13", issue_date: null, confirm_earlier_date: true },
      null,
    );
  });

  it("rejects an issue date on or after the new expiry", async () => {
    open();
    await screen.findByLabelText(/New expiry date/);
    fireEvent.change(screen.getByLabelText("Issue date (optional)"), {
      target: { value: "2028-04-01" },
    });
    next();
    expect(screen.getByLabelText("Issue date (optional)")).toHaveAccessibleDescription(
      "Must be before the new expiry date.",
    );
  });

  it("walks through details, documents and review, then renews and returns to the item", async () => {
    renewItemMock.mockResolvedValue({ ...ITEM, expiry_date: "2028-03-31", status: "healthy" });
    open();
    await screen.findByLabelText(/New expiry date/);
    fireEvent.change(screen.getByLabelText("Issue date (optional)"), {
      target: { value: "2027-03-20" },
    });
    next();
    expect(screen.getByRole("heading", { name: "Step 2 of 3: Documents" })).toBeInTheDocument();
    next(); // Skip documents
    expect(screen.getByRole("heading", { name: "Step 3 of 3: Review" })).toBeInTheDocument();
    expect(screen.getByText("31 Mar 2028")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Confirm renewal" }));
    expect(await screen.findByText("Item detail page")).toBeInTheDocument();
    expect(renewItemMock).toHaveBeenCalledWith(
      "item-1",
      { new_expiry_date: "2028-03-31", issue_date: "2027-03-20", confirm_earlier_date: false },
      null,
    );
  });

  it("shows the API's validation error and lets the user fix the dates", async () => {
    renewItemMock.mockRejectedValue(
      new ApiRequestError("Expiry must be later", 422, "VALIDATION_ERROR", "req-9"),
    );
    open();
    await screen.findByLabelText(/New expiry date/);
    next();
    next();
    fireEvent.click(screen.getByRole("button", { name: "Confirm renewal" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Expiry must be later");
    expect(alert).toHaveTextContent("req-9");
    fireEvent.click(within(alert).getByRole("button", { name: "Change the dates" }));
    expect(screen.getByRole("heading", { name: "Step 1 of 3: Details" })).toBeInTheDocument();
  });

  it("does not let a viewer renew", async () => {
    open("viewer");
    expect(
      await screen.findByRole("heading", { level: 1, name: "This item can't be renewed" }),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText(/New expiry date/)).not.toBeInTheDocument();
  });

  it("suggests the date for a custom cycle", async () => {
    open("owner", { ...ITEM, cycle_type: "custom", cycle_custom_days: 45 });
    expect(await screen.findByLabelText(/New expiry date/)).toHaveValue("2027-05-15");
    expect(screen.getByRole("option", { name: "Every 45 days" })).toBeInTheDocument();
  });

  it("uploads valid documents only after the renewal is saved", async () => {
    const order: string[] = [];
    renewItemMock.mockImplementation(() => {
      order.push("renew");
      return Promise.resolve({ ...ITEM, expiry_date: "2028-03-31" });
    });
    uploadMock.mockImplementation((_id, file) => {
      order.push(file.name);
      return Promise.reject(new Error("Network down"));
    });
    open();
    await screen.findByLabelText(/New expiry date/);
    next();
    fireEvent.change(screen.getByLabelText("browse files"), {
      target: {
        files: [
          new File(["MZ"], "setup.exe", { type: "application/x-msdownload" }),
          new File(["%PDF-1.7"], "certificate.pdf", { type: "application/pdf" }),
        ],
      },
    });
    const files = within(screen.getByRole("list", { name: "Selected files" })).getAllByRole(
      "listitem",
    );
    expect(files[0]).toHaveTextContent("Only PDF, JPG and PNG files can be uploaded.");
    expect(files[1]).toHaveTextContent("Ready to upload");
    next();
    expect(uploadMock).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Confirm renewal" }));
    // A failed upload does not lose the renewal: the user still lands on the item.
    expect(await screen.findByText("Item detail page")).toBeInTheDocument();
    expect(order).toEqual(["renew", "certificate.pdf"]);
  });
});
