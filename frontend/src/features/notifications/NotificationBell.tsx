import clsx from "clsx";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { BellIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";

import { useMarkAllRead, useMarkRead, useNotifications } from "./api";
import { NotificationEntry } from "./NotificationEntry";

const LATEST = 5;

/** US-22: the number of unread notifications, and a panel with the latest ones. */
export function NotificationBell() {
  const latest = useNotifications(1, LATEST, { live: true });
  const markRead = useMarkRead();
  const markAll = useMarkAllRead();
  const [open, setOpen] = useState(false);
  const wrapper = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const location = useLocation();
  const unread = latest.data?.unread_count ?? 0;

  useEffect(() => setOpen(false), [location.key]);
  useEffect(() => {
    if (!open) return;
    const outside = (target: EventTarget | null) =>
      target instanceof Node && !wrapper.current?.contains(target);
    const onLeave = (e: Event) => outside(e.target) && setOpen(false);
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener("pointerdown", onLeave);
    document.addEventListener("focusin", onLeave);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onLeave);
      document.removeEventListener("focusin", onLeave);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  function toggle() {
    if (!open) void latest.refetch();
    setOpen(!open);
  }

  return (
    <div ref={wrapper}>
      <button
        ref={button}
        type="button"
        onClick={toggle}
        aria-expanded={open}
        aria-controls="notification-panel"
        aria-label={unread > 0 ? `Notifications, ${unread} unread` : "Notifications"}
        className={clsx(
          "relative block rounded-full p-2 text-slate-600 hover:bg-slate-100",
          open && "bg-slate-100",
        )}
      >
        <BellIcon />
        {unread > 0 && (
          <span
            aria-hidden="true"
            className="absolute right-0 top-0 min-w-[1.125rem] rounded-full bg-status-expired px-1 text-center text-[0.6875rem] font-bold leading-[1.125rem] text-white"
          >
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>
      {open && (
        // Placed by the page header, so that it fits on a phone.
        <section
          id="notification-panel"
          aria-label="Latest notifications"
          className="absolute inset-x-3 top-full mt-1 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl sm:left-auto sm:right-8 sm:w-96"
        >
          <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
            <h2 className="font-semibold">Notifications</h2>
            {unread > 0 && (
              <button
                type="button"
                onClick={() => markAll.mutate()}
                disabled={markAll.isPending}
                className="text-sm font-semibold text-brand-600 hover:text-brand-700"
              >
                Mark all read
              </button>
            )}
          </div>
          {(markAll.isError || markRead.isError) && (
            <p role="alert" className="px-4 pt-3 text-sm font-medium text-status-expired">
              Not marked as read. Try again.
            </p>
          )}
          {latest.data ? (
            latest.data.data.length > 0 ? (
              <ul className="max-h-[60vh] divide-y divide-slate-200 overflow-y-auto">
                {latest.data.data.map((n) => (
                  <NotificationEntry key={n.id} notification={n} onRead={markRead.mutate} />
                ))}
              </ul>
            ) : (
              <p className="px-4 py-6 text-center text-sm text-slate-600">
                You&apos;re all caught up.
              </p>
            )
          ) : latest.isError ? (
            <div className="p-4">
              <QueryError error={latest.error} onRetry={() => void latest.refetch()} />
            </div>
          ) : (
            <p className="px-4 py-6 text-center text-sm text-slate-600">Loading notifications…</p>
          )}
          <Link
            to="/notifications"
            className="block border-t border-slate-200 px-4 py-3 text-center text-sm font-semibold text-brand-600 hover:bg-slate-50"
          >
            See all notifications
          </Link>
        </section>
      )}
    </div>
  );
}
