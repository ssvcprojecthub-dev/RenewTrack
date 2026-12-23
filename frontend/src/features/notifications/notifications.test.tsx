import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiRequest, type NotificationItem } from "@/api/workspace";
import { renderPage } from "@/test/render";

import { NotificationBell } from "./NotificationBell";
import { NotificationsPage } from "./NotificationsPage";

vi.mock("@/api/workspace", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/api/workspace")>()),
  apiRequest: vi.fn(),
}));

let inbox: NotificationItem[];
let failing: boolean;

const note = (n: number, read = false): NotificationItem => ({
  id: `note-${n}`,
  item_id: `item-${n}`,
  kind: "reminder",
  message: `Permit ${n} expires soon.`,
  read_at: read ? "2026-12-01T00:00:00Z" : null,
  created_at: new Date(Date.now() - n * 3_600_000).toISOString(),
});

beforeEach(() => {
  failing = false;
  vi.stubGlobal("scrollTo", vi.fn());
  vi.mocked(apiRequest).mockReset();
  vi.mocked(apiRequest).mockImplementation(async (path, init): Promise<never> => {
    const url = new URL(path, "http://test");
    if (url.pathname === "/api/v1/org/me") return { email_opt_out_noncritical: false } as never;
    if (failing) throw new Error("The server is busy.");
    if (init?.method) {
      const now = new Date().toISOString();
      const id = url.pathname.split("/").at(-2);
      const all = url.pathname.endsWith("/read-all");
      inbox = inbox.map((n) => (all || n.id === id ? { ...n, read_at: now } : n));
      return {} as never;
    }
    const page = Number(url.searchParams.get("page"));
    const size = Number(url.searchParams.get("page_size"));
    return {
      data: inbox.slice((page - 1) * size, page * size),
      unread_count: inbox.filter((n) => !n.read_at).length,
      meta: { page, page_size: size, total: inbox.length },
    } as never;
  });
});
afterEach(() => vi.useRealTimers());

const bell = (name: string) => screen.findByRole("button", { name });
const panel = () => screen.queryByRole("region", { name: "Latest notifications" });

describe("the bell", () => {
  const show = () =>
    renderPage(
      <>
        <NotificationBell />
        <button>Elsewhere</button>
      </>,
      { routes: [{ path: "/items/:id", element: <NotificationBell /> }] },
    );

  it("counts the unread ones and shows the latest", async () => {
    inbox = [1, 2, 3, 4, 5, 6].map((n) => note(n, n === 2));
    show();
    const button = await bell("Notifications, 5 unread");
    expect(button).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(within(panel()!).getAllByRole("listitem")).toHaveLength(5);
    expect(panel()).toHaveTextContent("Unread: Permit 1 expires soon.about 1 hour ago");
    expect(within(panel()!).getByRole("link", { name: "See all notifications" })).toHaveAttribute(
      "href",
      "/notifications",
    );
  });

  it("closes with Escape, or when the user goes on elsewhere", async () => {
    inbox = [];
    show();
    const button = await bell("Notifications");
    fireEvent.click(button);
    expect(await screen.findByText("You're all caught up.")).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(panel()).not.toBeInTheDocument();
    expect(button).toHaveFocus();
    fireEvent.click(button);
    fireEvent.pointerDown(panel()!);
    expect(panel()).toBeInTheDocument();
    fireEvent.pointerDown(screen.getByText("Elsewhere"));
    expect(panel()).not.toBeInTheDocument();
    fireEvent.click(button);
    act(() => screen.getByText("Elsewhere").focus());
    expect(panel()).not.toBeInTheDocument();
  });

  it("marks a notification read when its item is opened", async () => {
    inbox = [note(1), note(2)];
    show();
    fireEvent.click(await bell("Notifications, 2 unread"));
    fireEvent.click(within(panel()!).getAllByRole("link", { name: "Open item" })[0]!);
    expect(await bell("Notifications, 1 unread")).toBeInTheDocument();
    expect(panel()).not.toBeInTheDocument();
    expect(inbox.map((n) => n.read_at !== null)).toEqual([true, false]);
  });

  it("marks all read, and says so if that fails", async () => {
    inbox = [note(1), note(2)];
    show();
    fireEvent.click(await bell("Notifications, 2 unread"));
    failing = true;
    fireEvent.click(screen.getByRole("button", { name: "Mark all read" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Not marked as read.");
    failing = false;
    fireEvent.click(screen.getByRole("button", { name: "Mark all read" }));
    expect(await bell("Notifications")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Mark all read" })).not.toBeInTheDocument();
  });

  it("looks for new ones every minute", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    inbox = [];
    show();
    await bell("Notifications");
    inbox = [note(1)];
    await act(() => vi.advanceTimersByTimeAsync(61_000));
    expect(await bell("Notifications, 1 unread")).toBeInTheDocument();
  });
});

describe("the page", () => {
  it("shows them in pages and marks one read", async () => {
    inbox = Array.from({ length: 27 }, (_, n) => note(n + 1, n > 0));
    renderPage(<NotificationsPage />, { path: "/notifications" });
    fireEvent.click(await screen.findByRole("button", { name: "Mark read" }));
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Mark read" })).not.toBeInTheDocument(),
    );
    expect(screen.getByText("Showing 1–25 of 27")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Next" }));
    expect(await screen.findByText("Permit 27 expires soon.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Previous" })).toHaveAttribute(
      "href",
      "/notifications",
    );
  });

  it("offers a way back from a page that does not exist", async () => {
    inbox = [note(1)];
    renderPage(<NotificationsPage />, { path: "/notifications?page=4" });
    expect(await screen.findByRole("link", { name: "Go to the first page" })).toHaveAttribute(
      "href",
      "/notifications",
    );
  });

  it("can try again when loading failed", async () => {
    inbox = [note(1)];
    failing = true;
    renderPage(<NotificationsPage />, { path: "/notifications" });
    const again = await screen.findByRole("button", { name: /try again|retry/i });
    failing = false;
    fireEvent.click(again);
    expect(await screen.findByText("Permit 1 expires soon.")).toBeInTheDocument();
  });
});
