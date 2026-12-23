import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { apiRequest, type NotificationItem } from "@/api/workspace";
import { BellIcon, CheckCircleIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { EmailPreference } from "@/features/reminders/EmailPreference";

// US-22
export function NotificationsPage() {
  const qc = useQueryClient();
  const list = useQuery({
    queryKey: ["notifications"],
    queryFn: () =>
      apiRequest<{ data: NotificationItem[]; unread_count: number }>("/api/v1/notifications"),
  });

  const markRead = useMutation({
    mutationFn: (id: string) =>
      apiRequest<NotificationItem>(`/api/v1/notifications/${id}/read`, { method: "PATCH" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const markAll = useMutation({
    mutationFn: () =>
      apiRequest<{ updated: number }>("/api/v1/notifications/read-all", { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-4xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-slate-500">Inbox</p>
          <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
            Notifications
            {list.data && list.data.unread_count > 0 && (
              <span className="ml-2 rounded-full bg-brand-600 px-2.5 py-0.5 text-sm font-semibold text-white">
                {list.data.unread_count}
              </span>
            )}
          </h1>
        </div>
        {(list.data?.unread_count ?? 0) > 0 && (
          <button
            type="button"
            onClick={() => markAll.mutate()}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            Mark all read
          </button>
        )}
      </div>

      <div className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        {list.isPending ? (
          <p className="p-6 text-slate-600">Loading notifications…</p>
        ) : list.isError ? (
          <div className="p-5">
            <QueryError error={list.error} onRetry={() => void list.refetch()} />
          </div>
        ) : list.data.data.length === 0 ? (
          <div className="p-8 text-center">
            <BellIcon className="mx-auto h-10 w-10 text-slate-400" />
            <p className="mt-2 font-medium text-slate-800">You&apos;re all caught up</p>
            <p className="mt-1 text-sm text-slate-600">
              Renewal reminders and escalations will appear here.
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-200">
            {list.data.data.map((n) => (
              <li
                key={n.id}
                className={`flex flex-wrap items-center justify-between gap-3 p-4 ${
                  n.read_at ? "bg-white" : "bg-brand-50/40"
                }`}
              >
                <div className="min-w-0 flex-1">
                  <p className={`text-sm ${n.read_at ? "text-slate-700" : "font-semibold"}`}>
                    {n.message}
                  </p>
                  {n.item_id && (
                    <Link
                      to={`/items/${n.item_id}`}
                      className="mt-1 inline-block text-xs font-semibold text-brand-600 hover:underline"
                    >
                      Open item
                    </Link>
                  )}
                </div>
                {n.read_at ? (
                  <span className="inline-flex items-center gap-1 text-xs text-slate-500">
                    <CheckCircleIcon className="h-3.5 w-3.5 text-status-healthy" />
                    Read
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={() => markRead.mutate(n.id)}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Mark read
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
      <EmailPreference />
    </section>
  );
}
