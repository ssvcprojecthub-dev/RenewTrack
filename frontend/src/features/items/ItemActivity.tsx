import { useQuery } from "@tanstack/react-query";

import { apiRequest, type AuditEntry, type Category, type Member } from "@/api/workspace";
import { QueryError } from "@/components/QueryError";
import { formatDate } from "@/lib/dates";
import { CYCLE_LABEL } from "@/lib/recurrence";

import { useDataset } from "./api";

const PAGE_SIZE = 50;
const ACTION: Record<string, string> = {
  "item.created": "added this item",
  "item.updated": "edited this item",
  "item.renewed": "renewed this item",
  "item.acknowledged": "is working on the overdue renewal",
  "item.archived": "archived this item",
  "item.unarchived": "unarchived this item",
  "item.reminders_updated": "changed when reminders are sent",
  "document.uploaded": "uploaded a document",
  "document.deleted": "deleted a document",
};
const FIELD: Record<string, string> = {
  title: "Title",
  category_id: "Category",
  responsible_user_id: "Responsible person",
  cycle_type: "Renewal cycle",
  cycle_custom_days: "Days between renewals",
  issuing_authority: "Issuing authority",
  reference_number: "Reference number",
  cost: "Cost",
  tags: "Tags",
  expiry_date: "Expiry date",
  issue_date: "Issue date",
  offsets_days: "Days before expiry",
  overdue_repeat_days: "Repeat overdue every (days)",
  escalate_owner_after_days: "Escalate to owner after (days)",
};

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
        people,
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
  const { entries, total, people, names } = activity.data;
  return (
    <>
      <ol
        aria-label="Activity"
        className="divide-y divide-slate-200 rounded-lg border border-slate-200"
      >
        {entries.map((e) => (
          <li key={e.id} className="p-4">
            <p>
              <span className="font-medium">
                {(e.actor_user_id && people.get(e.actor_user_id)) || "Someone"}
              </span>{" "}
              {ACTION[e.action] ?? e.action}
            </p>
            {describe(e, names).map((line) => (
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

function describe(entry: AuditEntry, names: Map<string, string>): string[] {
  const changes = entry.changes ?? {};
  if (entry.entity_type === "document") return changes.name ? [String(changes.name)] : [];
  return Object.entries(changes).flatMap(([field, value]) => {
    if (field === "notes") return ["Notes changed"]; // too long to compare here
    if (!FIELD[field] || typeof value !== "object" || value === null) return [];
    const { from, to } = value as { from?: unknown; to?: unknown };
    return [`${FIELD[field]}: ${show(field, from, names)} → ${show(field, to, names)}`];
  });
}

function show(field: string, value: unknown, names: Map<string, string>): string {
  if (value === null || value === undefined) return "—";
  if (Array.isArray(value)) return value.join(", ") || "—";
  const text = String(value);
  if (field.endsWith("_date")) return formatDate(text);
  if (field === "cycle_type") return (CYCLE_LABEL as Record<string, string>)[text] ?? text;
  if (field === "title") return `“${text}”`;
  if (field.endsWith("_id")) return names.get(text) ?? "unknown";
  return text;
}
