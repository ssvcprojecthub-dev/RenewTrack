import { Link } from "react-router-dom";

import { QueryError } from "@/components/QueryError";
import { useAuth } from "@/features/auth/AuthProvider";
import { can } from "@/features/auth/permissions";
import { useItems, useStatusCounts } from "@/features/items/api";
import { itemsListHref } from "@/features/items/filters";
import type { ItemStatus } from "@/features/items/types";

import { NeedsActionList } from "./NeedsActionList";
import { StatusCountCards } from "./StatusCountCards";

// Urgent first (PRD §12.3). Archived items are not part of the dashboard.
const BUCKETS: readonly ItemStatus[] = [
  "expired",
  "expiring_7",
  "expiring_30",
  "expiring_90",
  "healthy",
];
const LIST_LIMIT = 10;

// US-16 (RT-254, RT-255)
export function DashboardPage() {
  const { role } = useAuth();
  const countQueries = useStatusCounts(BUCKETS);
  const expired = useItems({ status: "expired", page_size: LIST_LIMIT });
  const expiring = useItems({ status: "expiring_7", page_size: LIST_LIMIT });

  const queries = [...countQueries, expired, expiring];
  const failed = queries.find((q) => q.isError);
  const counts = BUCKETS.map((status, i) => ({ status, count: countQueries[i].data }));
  const countsLoaded = counts.every((c) => c.count !== undefined);
  const isEmpty = countsLoaded && counts.every((c) => c.count === 0);

  const needsAction = [...(expired.data?.data ?? []), ...(expiring.data?.data ?? [])].sort(
    (a, b) => a.days_until_expiry - b.days_until_expiry,
  );
  const needsActionTotal = (expired.data?.meta.total ?? 0) + (expiring.data?.meta.total ?? 0);
  const listLoading = expired.isPending || expiring.isPending;

  return (
    <section aria-labelledby="page-title" className="max-w-6xl">
      <h1 id="page-title" className="text-2xl font-semibold">
        Dashboard
      </h1>

      {failed ? (
        <div className="mt-6">
          <QueryError
            error={failed.error}
            onRetry={() => queries.filter((q) => q.isError).forEach((q) => void q.refetch())}
          />
        </div>
      ) : isEmpty ? (
        <EmptyState canWrite={can(role, "items.write")} />
      ) : (
        <>
          <section aria-labelledby="status-title" className="mt-6">
            <h2 id="status-title" className="sr-only">
              Items by status
            </h2>
            <StatusCountCards counts={counts} />
          </section>

          <section aria-labelledby="action-title" className="mt-8">
            <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
              <h2 id="action-title" className="text-lg font-semibold">
                Needs action this week
              </h2>
              {needsActionTotal > needsAction.length && (
                <span className="text-sm">
                  Showing {needsAction.length} of {needsActionTotal}:{" "}
                  <Link to={itemsListHref({ status: "expired" })} className="underline">
                    all expired
                  </Link>
                  ,{" "}
                  <Link to={itemsListHref({ status: "expiring_7" })} className="underline">
                    all expiring in 7 days
                  </Link>
                </span>
              )}
            </div>
            {listLoading ? (
              <p aria-busy="true" className="rounded border bg-white p-4 text-gray-600">
                Loading items…
              </p>
            ) : (
              <NeedsActionList items={needsAction} />
            )}
          </section>
        </>
      )}
    </section>
  );
}

function EmptyState({ canWrite }: { canWrite: boolean }) {
  return (
    <div className="mt-6 rounded border bg-white p-6">
      <h2 className="text-lg font-semibold">No compliance items yet</h2>
      {canWrite ? (
        <>
          <p className="mt-1 text-gray-700">
            Add the licences, certificates, policies and contracts you need to renew, and RenewTrack
            will remind you before they expire.
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <Link
              to="/items/new"
              className="rounded bg-blue-700 px-3 py-1.5 font-medium text-white hover:bg-blue-800"
            >
              Add your first item
            </Link>
            <Link
              to="/onboarding"
              className="rounded border border-gray-500 px-3 py-1.5 font-medium hover:bg-gray-100"
            >
              Apply an industry template
            </Link>
          </div>
        </>
      ) : (
        <p className="mt-1 text-gray-700">
          Nothing has been added yet. Ask an owner or admin to add your organization&apos;s items.
        </p>
      )}
    </div>
  );
}
