import clsx from "clsx";
import { Link } from "react-router-dom";

import { itemsListHref } from "@/features/items/filters";
import type { DashboardSummary } from "@/features/items/types";

/** Expired, soon-expiring and active items per location. */
export function LocationBreakdown({ locations }: { locations: DashboardSummary["locations"] }) {
  return (
    <section
      aria-labelledby="locations-title"
      className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"
    >
      <h2 id="locations-title" className="px-5 pb-3 pt-5 text-lg font-semibold">
        By location
      </h2>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-y border-slate-100 bg-slate-50 text-slate-600">
            <tr>
              <th scope="col" className="px-5 py-2 font-semibold">
                Location
              </th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">
                Expired
              </th>
              <th scope="col" className="px-3 py-2 text-right font-semibold">
                In 30 days
              </th>
              <th scope="col" className="px-5 py-2 text-right font-semibold">
                Active
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {locations.map((l) => (
              <tr key={l.location_id}>
                <th scope="row" className="px-5 py-3 font-medium">
                  <Link
                    to={itemsListHref({ location_id: l.location_id })}
                    className="text-brand-700 hover:underline"
                  >
                    {l.location_name}
                  </Link>
                </th>
                <td
                  className={clsx(
                    "px-3 py-3 text-right tabular-nums",
                    l.counts.expired > 0 && "font-semibold text-status-expired",
                  )}
                >
                  {l.counts.expired}
                </td>
                <td className="px-3 py-3 text-right tabular-nums">
                  {l.counts.expiring_7 + l.counts.expiring_30}
                </td>
                <td className="px-5 py-3 text-right tabular-nums">{l.total_active}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
