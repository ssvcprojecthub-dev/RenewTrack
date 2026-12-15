import clsx from "clsx";
import { Link } from "react-router-dom";

import { STATUS_META } from "@/components/StatusBadge";
import { itemsListHref } from "@/features/items/filters";
import type { ItemStatus } from "@/features/items/types";

const BORDER: Record<ItemStatus, string> = {
  expired: "border-status-expired",
  expiring_7: "border-status-exp7",
  expiring_30: "border-status-exp30",
  expiring_90: "border-status-exp90",
  healthy: "border-status-healthy",
  archived: "border-status-archived",
};

export type StatusCount = { status: ItemStatus; count: number | undefined };

/** One card per status bucket, most urgent first. Each opens the item list filtered to it. */
export function StatusCountCards({ counts }: { counts: readonly StatusCount[] }) {
  return (
    <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
      {counts.map(({ status, count }) => {
        const meta = STATUS_META[status];
        const loading = count === undefined;
        return (
          <li key={status}>
            <Link
              to={itemsListHref({ status })}
              aria-busy={loading}
              className={clsx(
                "block h-full rounded border border-l-8 bg-white p-4 shadow-sm",
                "hover:bg-gray-50",
                BORDER[status],
              )}
            >
              <span className="flex items-center gap-1 text-sm font-medium text-gray-800">
                <span aria-hidden="true">{meta.icon}</span>
                {meta.label}
              </span>
              <span className="mt-2 block text-3xl font-semibold tabular-nums">
                {loading ? (
                  <span className="text-gray-400">
                    <span aria-hidden="true">–</span>
                    <span className="sr-only">Loading</span>
                  </span>
                ) : (
                  count
                )}
              </span>
              <span className="mt-1 block text-sm text-gray-600">
                {count === 1 ? "item" : "items"} · View list
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
