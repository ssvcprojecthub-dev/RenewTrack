import clsx from "clsx";
import { Link } from "react-router-dom";

import { ArrowRightIcon } from "@/components/icons";
import { STATUS_META } from "@/components/StatusBadge";
import { itemsListHref, type ItemFilters } from "@/features/items/filters";
import type { ItemStatus } from "@/features/items/types";

export type StatusCount = { status: ItemStatus; count: number | undefined };

/** One tinted card per status bucket, most urgent first. Each opens the filtered item list. */
export function StatusCountCards({
  counts,
  filters = {},
}: {
  counts: readonly StatusCount[];
  /** Added to every link, so a card opens the items it counted. */
  filters?: ItemFilters;
}) {
  return (
    <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
      {counts.map(({ status, count }) => {
        const meta = STATUS_META[status];
        const loading = count === undefined;
        return (
          <li key={status}>
            <Link
              to={itemsListHref({ ...filters, status })}
              aria-busy={loading}
              className={clsx(
                "group flex h-full items-center gap-3 rounded-xl border p-3 transition hover:-translate-y-0.5 hover:shadow-md sm:flex-col sm:items-stretch sm:gap-0 sm:p-4",
                meta.soft,
                meta.border,
              )}
            >
              <meta.Icon className={clsx("h-6 w-6 shrink-0", meta.text)} />
              <span className="min-w-0">
                <span className="block text-2xl font-bold tabular-nums text-slate-900 sm:mt-3 sm:text-3xl">
                  {loading ? (
                    <span className="text-slate-300">
                      <span aria-hidden="true">–</span>
                      <span className="sr-only">Loading</span>
                    </span>
                  ) : (
                    count
                  )}
                </span>
                <span className="block text-xs font-medium text-slate-700 sm:mt-1 sm:text-sm">
                  {meta.label}
                </span>
              </span>
              <span className="mt-auto hidden justify-end pt-3 text-slate-600 group-hover:text-slate-900 sm:flex">
                <ArrowRightIcon className="h-4 w-4" />
                <span className="sr-only">View list</span>
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
