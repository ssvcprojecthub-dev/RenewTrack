import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";

import { apiRequest, type AuditEntry } from "@/api/workspace";
import { ShieldIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";

// US-26
export function AuditLogPage() {
  const [action, setAction] = useState("");
  const actionId = useId();
  const query = action.trim() ? `?action=${encodeURIComponent(action.trim())}` : "";

  const audit = useQuery({
    queryKey: ["audit", action],
    queryFn: () =>
      apiRequest<{ data: AuditEntry[]; meta: { total: number } }>(`/api/v1/audit${query}`),
  });

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-6xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-slate-500">Security</p>
          <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
            Audit Log
          </h1>
          <p className="mt-1 text-slate-600">
            Immutable history of logins, item changes, renewals, and workspace updates.
          </p>
        </div>
        <div className="w-full sm:w-64">
          <label htmlFor={actionId} className="sr-only">
            Filter by action
          </label>
          <input
            id={actionId}
            value={action}
            onChange={(e) => setAction(e.target.value)}
            placeholder="Filter action (e.g. item.)"
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          />
        </div>
      </div>

      <div className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        {audit.isPending ? (
          <p className="p-6 text-slate-600">Loading audit log…</p>
        ) : audit.isError ? (
          <div className="p-5">
            <QueryError error={audit.error} onRetry={() => void audit.refetch()} />
          </div>
        ) : audit.data.data.length === 0 ? (
          <div className="p-8 text-center">
            <ShieldIcon className="mx-auto h-10 w-10 text-slate-400" />
            <p className="mt-2 font-medium text-slate-800">No audit entries found</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-3">Time</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Entity</th>
                  <th className="px-4 py-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {audit.data.data.map((entry) => (
                  <tr key={entry.id}>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-600">
                      {new Date(entry.created_at).toLocaleString()}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-medium text-slate-900">
                      {entry.action}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-700">
                      {entry.entity_type}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">
                      {entry.changes ? JSON.stringify(entry.changes) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
