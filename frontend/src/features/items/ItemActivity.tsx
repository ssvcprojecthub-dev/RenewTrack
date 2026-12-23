import { useQuery } from "@tanstack/react-query";

import { apiRequest, type AuditEntry, type Category, type Member } from "@/api/workspace";
import { QueryError } from "@/components/QueryError";
import { describeAction, describeChanges } from "@/features/audit/describe";

import { useDataset } from "./api";

const PAGE_SIZE = 50;
/** Who did what to this item and its documents, newest first. For people who may read the audit log. */
export function ItemActivity({ itemId }: { itemId: string }) {
  const sampleData = useDataset() !== null;
  const activity = useQuery({
    // Under "items", so every change to an item refreshes it.
    queryKey: ["items", "activity", itemId],
    queryFn: async () => {
      const [log, members, categories] = await Promise.all([
        apiRequest<{ data: AuditEntry[]; meta: { total: number } }>(
          `/api/v1/audit?item_id=${itemId}&page_size=${PAGE_SIZE}`,
        ),
        apiRequest<Member[]>("/api/v1/org/members"),
        apiRequest<Category[]>("/api/v1/items/categories"),
      ]);
      const people = new Map(members.map((m) => [m.user_id, m.name]));
      return {
        entries: log.data,
        total: log.meta.total,
        names: new Map([...people, ...categories.map((c) => [c.id, c.name] as const)]),
      };
    },
    refetchOnMount: "always", // uploads do not refresh item queries
    enabled: !sampleData,
  });

  if (sampleData) return <p className="text-slate-600">Sample data has no activity.</p>;
  if (activity.isPending) {
    return (
      <p aria-busy="true" className="text-slate-600">
        Loading activity…
      </p>
    );
  }
  if (activity.isError) {
    return <QueryError error={activity.error} onRetry={() => void activity.refetch()} />;
  }
  const { entries, total, names } = activity.data;
  return (
    <>
      <ol
        aria-label="Activity"
        className="divide-y divide-slate-200 rounded-lg border border-slate-200"
      >
        {entries.map((e) => (
          <li key={e.id} className="p-4">
            <p>
              <span className="font-medium">{e.actor_name ?? "Someone"}</span> {describeAction(e)}
            </p>
            {describeChanges(e, names).map((line) => (
              <p key={line} className="break-words text-sm text-slate-700">
                {line}
              </p>
            ))}
            <time dateTime={e.created_at} className="text-sm text-slate-500">
              {new Date(e.created_at).toLocaleString()}
            </time>
          </li>
        ))}
      </ol>
      {total > entries.length && (
        <p className="mt-3 text-sm text-slate-600">
          Showing the latest {entries.length} of {total} changes.
        </p>
      )}
    </>
  );
}
