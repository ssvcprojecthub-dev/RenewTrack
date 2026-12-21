import { Link } from "react-router-dom";

import {
  ArrowRightIcon,
  CalendarIcon,
  CheckCircleIcon,
  LayersIcon,
  PlusIcon,
} from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { useAuth } from "@/features/auth/AuthProvider";
import { can } from "@/features/auth/permissions";
import { useDashboardSummary, useItems } from "@/features/items/api";
import { itemsListHref } from "@/features/items/filters";
import { ItemRows } from "@/features/items/ItemRows";
import type { ItemStatus } from "@/features/items/types";
import { formatDate, greeting, localDatePlus } from "@/lib/dates";

import { QuickActions } from "./QuickActions";
import { RenewalHealth } from "./RenewalHealth";
import { StatusCountCards } from "./StatusCountCards";

// Urgent first (PRD §12.3).
const BUCKETS: readonly ItemStatus[] = [
  "expired",
  "expiring_7",
  "expiring_30",
  "expiring_90",
  "healthy",
  "archived",
];
const LIST_LIMIT = 10;

// US-16 (RT-252, RT-254, RT-255)
export function DashboardPage() {
  const { role } = useAuth();
  const canWrite = can(role, "items.write");
  const summary = useDashboardSummary();
  const expired = useItems({ status: "expired", page_size: LIST_LIMIT });
  const expiring = useItems({ status: "expiring_7", page_size: LIST_LIMIT });

  const queries = [summary, expired, expiring];
  const failed = queries.find((q) => q.isError);
  const counts = BUCKETS.map((status) => ({ status, count: summary.data?.totals[status] }));
  const countsLoaded = counts.every((c) => c.count !== undefined);
  const isEmpty = countsLoaded && counts.every((c) => c.count === 0);

  const needsAction = [...(expired.data?.data ?? []), ...(expiring.data?.data ?? [])].sort(
    (a, b) => a.days_until_expiry - b.days_until_expiry,
  );
  const needsActionTotal = (expired.data?.meta.total ?? 0) + (expiring.data?.meta.total ?? 0);
  const listLoading = expired.isPending || expiring.isPending;
  const today = localDatePlus(0);

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-7xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-slate-500">Dashboard</p>
          <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
            {greeting()}
          </h1>
          <p className="mt-1 text-slate-600">Here&apos;s your renewal and compliance overview.</p>
        </div>
        <div className="flex items-center gap-4">
          <p className="hidden items-center gap-2 text-sm text-slate-600 sm:flex">
            <CalendarIcon className="h-4 w-4" />
            As of <time dateTime={today}>{formatDate(today)}</time>
          </p>
          {canWrite && (
            <Link
              to="/items/new"
              className="hidden items-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 font-semibold text-white shadow-sm hover:bg-brand-700 md:inline-flex"
            >
              <PlusIcon className="h-5 w-5" />
              Add Item
            </Link>
          )}
        </div>
      </div>

      {failed ? (
        <div className="mt-6">
          <QueryError
            error={failed.error}
            onRetry={() => queries.filter((q) => q.isError).forEach((q) => void q.refetch())}
          />
        </div>
      ) : isEmpty ? (
        <EmptyState canWrite={canWrite} />
      ) : (
        <>
          <section aria-labelledby="status-title" className="mt-6">
            <h2 id="status-title" className="sr-only">
              Items by status
            </h2>
            <StatusCountCards counts={counts} />
          </section>

          <div className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,1fr)_18rem]">
            <section
              aria-labelledby="action-title"
              className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"
            >
              <div className="flex flex-wrap items-start justify-between gap-2 px-5 pb-3 pt-5">
                <div>
                  <h2 id="action-title" className="flex items-center gap-2 text-lg font-semibold">
                    Needs action this week
                    {!listLoading && (
                      <span className="rounded-full bg-red-600 px-2 py-0.5 text-xs font-semibold text-white">
                        {needsActionTotal}
                        <span className="sr-only"> items</span>
                      </span>
                    )}
                  </h2>
                  <p className="text-sm text-slate-500">
                    Expired or expiring within 7 days, most urgent first
                  </p>
                </div>
                <Link
                  to={itemsListHref({ expiry_to: localDatePlus(7) })}
                  className="inline-flex items-center gap-1 text-sm font-semibold text-brand-600 hover:text-brand-700"
                >
                  View all
                  <ArrowRightIcon className="h-4 w-4" />
                </Link>
              </div>
              {listLoading ? (
                <p aria-busy="true" className="px-5 py-6 text-slate-600">
                  Loading items…
                </p>
              ) : needsAction.length === 0 ? (
                <p className="flex items-center gap-2 px-5 py-6 text-slate-700">
                  <CheckCircleIcon className="h-5 w-5 text-status-healthy" />
                  Nothing needs action this week.
                </p>
              ) : (
                <ItemRows items={needsAction} />
              )}
            </section>

            <RenewalHealth counts={counts} />
          </div>

          <div className="mt-6">
            <QuickActions />
          </div>
        </>
      )}
    </section>
  );
}

function EmptyState({ canWrite }: { canWrite: boolean }) {
  return (
    <div className="mt-6 rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm">
      <CalendarIcon className="mx-auto h-12 w-12 text-brand-600" />
      <h2 className="mt-3 text-xl font-semibold">No compliance items yet</h2>
      {canWrite ? (
        <>
          <p className="mx-auto mt-1 max-w-md text-slate-600">
            Add the licences, certificates, policies and contracts you need to renew, and RenewTrack
            will remind you before they expire.
          </p>
          <div className="mt-5 flex flex-wrap justify-center gap-3">
            <Link
              to="/items/new"
              className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 font-semibold text-white hover:bg-brand-700"
            >
              <PlusIcon className="h-5 w-5" />
              Add your first item
            </Link>
            <Link
              to="/onboarding"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 font-semibold hover:bg-slate-50"
            >
              <LayersIcon className="h-5 w-5" />
              Apply an industry template
            </Link>
          </div>
        </>
      ) : (
        <p className="mt-1 text-slate-600">
          Nothing has been added yet. Ask an owner or admin to add your organization&apos;s items.
        </p>
      )}
    </div>
  );
}
