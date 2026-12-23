import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { describeEvent } from "@/features/audit/describe";
import { useDataset } from "@/features/items/api";

import { fetchActivity } from "./fetchActivity";

/** Latest audit entries, for roles that can read the audit log. */
export function RecentActivity() {
  const dataset = useDataset();
  const activity = useQuery({
    // Under "items" so it refreshes with every item change.
    queryKey: ["items", "activity", dataset],
    queryFn: () => fetchActivity(dataset),
  });
  return (
    <section
      aria-labelledby="activity-title"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 id="activity-title" className="text-lg font-semibold">
          Recent activity
        </h2>
        <Link to="/audit" className="text-sm font-semibold text-brand-600 hover:text-brand-700">
          Audit log
        </Link>
      </div>
      {activity.isPending ? (
        <p className="mt-3 text-slate-600">Loading activity…</p>
      ) : activity.isError ? (
        <p className="mt-3 text-slate-600">Recent activity could not be loaded.</p>
      ) : activity.data.length === 0 ? (
        <p className="mt-3 text-slate-600">No activity yet.</p>
      ) : (
        <ul className="mt-3 divide-y divide-slate-100 text-sm">
          {activity.data.map((entry) => (
            <li key={entry.id} className="flex flex-wrap justify-between gap-x-4 py-2">
              <span className="min-w-0 break-words">
                <span className="font-medium">{describeEvent(entry).who}</span>{" "}
                {describeEvent(entry).what}
                {entry.item_title && `: ${entry.item_title}`}
              </span>
              <time dateTime={entry.created_at} className="text-slate-500">
                {new Date(entry.created_at).toLocaleString(undefined, {
                  dateStyle: "medium",
                  timeStyle: "short",
                })}
              </time>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
