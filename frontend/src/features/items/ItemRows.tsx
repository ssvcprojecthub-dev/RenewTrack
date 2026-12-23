import clsx from "clsx";
import { Link } from "react-router-dom";

import { ChevronRightIcon, FileIcon } from "@/components/icons";
import { StatusBadge } from "@/components/StatusBadge";
import type { Item } from "./types";
import { describeDaysLeft, formatDate } from "@/lib/dates";

const ROW = "lg:grid lg:grid-cols-[minmax(0,1fr)_8.5rem_10.5rem_1.25rem] lg:items-center lg:gap-4";

/** Item rows: a table layout on desktop, stacked cards on mobile. Each row opens the item. */
export function ItemRows({ items }: { items: readonly Item[] }) {
  return (
    <div>
      <div
        aria-hidden="true"
        className={clsx(
          ROW,
          "hidden border-y border-slate-100 bg-slate-50 px-5 py-2 text-xs font-semibold uppercase tracking-wide text-slate-500",
        )}
      >
        <span>Item</span>
        <span>Expiry date</span>
        <span>Status</span>
        <span />
      </div>
      <ul className="divide-y divide-slate-100">
        {items.map((item) => {
          const expired = item.status === "expired"; // archived items need no action
          return (
            <li key={item.id}>
              <Link
                to={`/items/${item.id}`}
                className={clsx(ROW, "flex items-start gap-3 px-5 py-3.5 hover:bg-slate-50")}
              >
                <span className="flex min-w-0 flex-1 items-center gap-3">
                  <span
                    className={clsx(
                      "grid h-9 w-9 shrink-0 place-items-center rounded-lg",
                      expired ? "bg-red-50 text-status-expired" : "bg-slate-100 text-slate-600",
                    )}
                  >
                    <FileIcon className="h-5 w-5" />
                  </span>
                  <span className="min-w-0">
                    <span className="block font-semibold leading-snug text-slate-900">
                      {item.title}
                    </span>
                    <span
                      className={clsx(
                        "block text-sm lg:hidden",
                        expired ? "text-status-expired" : "text-slate-600",
                      )}
                    >
                      {describeDaysLeft(item.days_until_expiry)}
                    </span>
                    <span className="mt-1.5 block lg:hidden">
                      <StatusBadge status={item.status} />
                    </span>
                  </span>
                </span>
                <span className="hidden text-sm lg:block">
                  <time dateTime={item.expiry_date} className="block font-medium text-slate-900">
                    {formatDate(item.expiry_date)}
                  </time>
                  <span className={expired ? "text-status-expired" : "text-slate-600"}>
                    {describeDaysLeft(item.days_until_expiry)}
                  </span>
                </span>
                <span className="hidden shrink-0 lg:block">
                  <StatusBadge status={item.status} />
                </span>
                <ChevronRightIcon className="h-5 w-5 shrink-0 self-center text-slate-400" />
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
