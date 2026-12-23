import clsx from "clsx";
import { Link, useSearchParams } from "react-router-dom";

import { BellIcon, CheckCircleIcon } from "@/components/icons";
import { Pagination } from "@/components/Pagination";
import { QueryError } from "@/components/QueryError";
import { EmailPreference } from "@/features/reminders/EmailPreference";

import { useMarkAllRead, useMarkRead, useNotifications } from "./api";
import { NotificationEntry } from "./NotificationEntry";

const PAGE_SIZE = 25;

// US-22
export function NotificationsPage() {
  const given = useSearchParams()[0].get("page") ?? "";
  const list = useNotifications(/^[1-9]\d{0,5}$/.test(given) ? Number(given) : 1, PAGE_SIZE);
  const markRead = useMarkRead();
  const markAll = useMarkAllRead();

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
            disabled={markAll.isPending}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            Mark all read
          </button>
        )}
      </div>

      {(markAll.isError || markRead.isError) && (
        <p role="alert" className="mt-3 text-sm font-medium text-status-expired">
          Not marked as read. Try again.
        </p>
      )}
      <div className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        {list.isPending ? (
          <p className="p-6 text-slate-600">Loading notifications…</p>
        ) : !list.data ? (
          <div className="p-5">
            <QueryError error={list.error} onRetry={() => void list.refetch()} />
          </div>
        ) : list.data.meta.total === 0 ? (
          <div className="p-8 text-center">
            <BellIcon className="mx-auto h-10 w-10 text-slate-400" />
            <p className="mt-2 font-medium text-slate-800">You&apos;re all caught up</p>
            <p className="mt-1 text-sm text-slate-600">
              Reminders about your items will appear here.
            </p>
          </div>
        ) : (
          <div
            aria-busy={list.isPlaceholderData}
            className={clsx("transition-opacity", list.isPlaceholderData && "opacity-60")}
          >
            {list.data.data.length === 0 ? (
              <p className="p-8 text-center text-slate-600">
                There is nothing on this page.{" "}
                <Link to="/notifications" className="font-semibold text-brand-600 hover:underline">
                  Go to the first page
                </Link>
              </p>
            ) : (
              <>
                <ul className="divide-y divide-slate-200">
                  {list.data.data.map((n) => (
                    <NotificationEntry key={n.id} notification={n} onRead={markRead.mutate}>
                      {n.read_at ? (
                        <span className="inline-flex items-center gap-1 text-xs text-slate-600">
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
                    </NotificationEntry>
                  ))}
                </ul>
                <Pagination
                  page={list.data.meta.page}
                  pageSize={list.data.meta.page_size}
                  total={list.data.meta.total}
                  href={(page) => (page > 1 ? `/notifications?page=${page}` : "/notifications")}
                />
              </>
            )}
          </div>
        )}
      </div>
      <EmailPreference />
    </section>
  );
}
