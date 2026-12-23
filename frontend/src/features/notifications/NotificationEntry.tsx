import clsx from "clsx";
import { formatDistanceToNow, parseISO } from "date-fns";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import type { NotificationItem } from "@/api/workspace";

/** One notification. Opening its item also marks it read. */
export function NotificationEntry({
  notification: n,
  onRead,
  children,
}: {
  notification: NotificationItem;
  onRead: (id: string) => void;
  /** Shown at the end, e.g. a button. */
  children?: ReactNode;
}) {
  const unread = n.read_at === null;
  return (
    <li
      className={clsx(
        "flex flex-wrap items-center justify-between gap-3 px-4 py-3",
        unread && "bg-brand-50/40",
      )}
    >
      <div className="min-w-0 flex-1">
        <p className={clsx("break-words text-sm", unread ? "font-semibold" : "text-slate-700")}>
          {unread && <span className="sr-only">Unread: </span>}
          {n.message}
        </p>
        <p className="mt-1 flex gap-3 text-xs text-slate-600">
          <time dateTime={n.created_at}>
            {formatDistanceToNow(parseISO(n.created_at), { addSuffix: true })}
          </time>
          {n.item_id && (
            <Link
              to={`/items/${n.item_id}`}
              onClick={() => unread && onRead(n.id)}
              className="font-semibold text-brand-600 hover:underline"
            >
              Open item
            </Link>
          )}
        </p>
      </div>
      {children}
    </li>
  );
}
