import { Link } from "react-router-dom";

import { StatusBadge } from "@/components/StatusBadge";
import type { Item } from "@/features/items/types";
import { describeDaysLeft, formatDate } from "@/lib/dates";

/** Items expired or expiring within 7 days, most urgent first. */
export function NeedsActionList({ items }: { items: readonly Item[] }) {
  if (items.length === 0) {
    return (
      <p className="rounded border bg-white p-4 text-gray-700">
        <span aria-hidden="true">✓ </span>
        Nothing needs action this week.
      </p>
    );
  }
  return (
    <ul className="divide-y rounded border bg-white">
      {items.map((item) => (
        <li key={item.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center">
          <div className="min-w-0 flex-1">
            <Link
              to={`/items/${item.id}`}
              className="font-medium text-blue-800 underline-offset-2 hover:underline"
            >
              {item.title}
            </Link>
            <p className="mt-0.5 text-sm text-gray-700">
              {describeDaysLeft(item.days_until_expiry)} ·{" "}
              <time dateTime={item.expiry_date}>{formatDate(item.expiry_date)}</time>
            </p>
          </div>
          <StatusBadge status={item.status} />
        </li>
      ))}
    </ul>
  );
}
