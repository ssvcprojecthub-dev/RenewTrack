import clsx from "clsx";
import type { ReactNode } from "react";
import { Link, useLocation, useParams } from "react-router-dom";

import { ApiRequestError } from "@/api/errors";
import {
  AlertIcon,
  CalendarIcon,
  CheckCircleIcon,
  ChevronRightIcon,
  ClockIcon,
  CloseIcon,
  FileIcon,
  SlidersIcon,
} from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { StatusBadge } from "@/components/StatusBadge";
import { Tabs } from "@/components/Tabs";
import { useAuth } from "@/features/auth/AuthProvider";
import { can } from "@/features/auth/permissions";
import { CYCLE_LABEL } from "@/lib/recurrence";
import { describeDaysLeft, formatDate } from "@/lib/dates";

import { useItem } from "./api";
import type { Item } from "./types";

export type RenewedState = { renewedTo?: string };

// US-09, US-13, US-14: item detail. Renew is two clicks from the dashboard (row → Renew).
export function ItemDetailPage() {
  const { itemId = "" } = useParams();
  const location = useLocation();
  const renewedTo = (location.state as RenewedState | null)?.renewedTo;
  const { role } = useAuth();
  const item = useItem(itemId);

  if (item.isPending) {
    return (
      <p aria-busy="true" className="text-slate-600">
        Loading item…
      </p>
    );
  }
  if (item.isError) {
    if (item.error instanceof ApiRequestError && item.error.status === 404) {
      return (
        <section aria-labelledby="page-title" className="mx-auto max-w-3xl">
          <h1 id="page-title" className="text-2xl font-semibold">
            Item not found
          </h1>
          <p className="mt-2 text-slate-600">
            It may have been deleted, or you may not have access to it.
          </p>
          <Link to="/items" className="mt-4 inline-block font-semibold text-brand-600">
            Back to items
          </Link>
        </section>
      );
    }
    return <QueryError error={item.error} onRetry={() => void item.refetch()} />;
  }

  const data = item.data;
  const canRenew = can(role, "items.renew") && !data.archived;
  const canEdit = can(role, "items.write");
  const subtitle = [data.issuing_authority, data.reference_number].filter(Boolean).join(" · ");

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-6xl">
      <nav aria-label="Breadcrumb" className="text-sm text-slate-500">
        <ol className="flex flex-wrap items-center gap-1">
          <li>
            <Link to="/items" className="hover:text-slate-800 hover:underline">
              Items
            </Link>
          </li>
          <li aria-hidden="true">
            <ChevronRightIcon className="h-4 w-4" />
          </li>
          <li aria-current="page" className="font-medium text-slate-700">
            {data.title}
          </li>
        </ol>
      </nav>

      {renewedTo && (
        <p
          role="status"
          className="mt-4 flex items-center gap-2 rounded-lg border border-green-200 bg-green-50 px-4 py-3 text-status-healthy"
        >
          <CheckCircleIcon className="h-5 w-5 shrink-0" />
          Renewed. The new expiry date is {formatDate(renewedTo)}.
        </p>
      )}

      <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-3">
            <h1 id="page-title" className="text-2xl font-semibold sm:text-[2rem] sm:leading-10">
              {data.title}
            </h1>
            <StatusBadge status={data.status} />
          </div>
          {subtitle && <p className="mt-1 text-slate-600">{subtitle}</p>}
        </div>
        <div className="flex gap-2">
          {canRenew && (
            <Link
              to={`/items/${data.id}/renew`}
              className="inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 font-semibold text-white shadow-sm hover:bg-brand-700"
            >
              <ClockIcon className="h-5 w-5" />
              Renew
            </Link>
          )}
          {canEdit && (
            <Link
              to={`/items/${data.id}/edit`}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 font-semibold hover:bg-slate-50"
            >
              <SlidersIcon className="h-5 w-5" />
              Edit
            </Link>
          )}
        </div>
      </div>

      <div className="mt-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-6">
        <Tabs
          label="Item sections"
          tabs={[
            {
              id: "overview",
              label: "Overview",
              content: <Overview item={data} canRenew={canRenew} />,
            },
            {
              id: "history",
              label: "Renewal history",
              content: (
                <Placeholder
                  Icon={CalendarIcon}
                  title="Renewal history isn't available yet"
                  body="Past renewals will be listed here once the history endpoint exists."
                />
              ),
            },
            {
              id: "documents",
              label: "Documents",
              content: (
                <Placeholder
                  Icon={FileIcon}
                  title="Documents aren't available yet"
                  body="Uploaded certificates and receipts will be listed here."
                />
              ),
            },
          ]}
        />
      </div>
    </section>
  );
}

function Overview({ item, canRenew }: { item: Item; canRenew: boolean }) {
  const rows: [string, ReactNode][] = [
    ["Status", <StatusBadge key="s" status={item.status} />],
    [
      "Expiry date",
      <span key="e">
        <time dateTime={item.expiry_date} className="font-medium">
          {formatDate(item.expiry_date)}
        </time>{" "}
        <span className={item.days_until_expiry < 0 ? "text-status-expired" : "text-slate-600"}>
          ({describeDaysLeft(item.days_until_expiry)})
        </span>
      </span>,
    ],
    ["Renewal frequency", CYCLE_LABEL[item.cycle_type]],
    ["Issuing authority", item.issuing_authority ?? "—"],
    ["Reference number", item.reference_number ?? "—"],
    ["Tags", item.tags.length ? item.tags.join(", ") : "—"],
  ];
  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <section aria-labelledby="key-info" className="rounded-lg border border-slate-200 p-4">
        <h2 id="key-info" className="font-semibold">
          Key information
        </h2>
        <dl className="mt-3 divide-y divide-slate-100 text-sm">
          {rows.map(([term, value]) => (
            <div
              key={term}
              className="grid grid-cols-[7rem_minmax(0,1fr)] gap-3 py-2.5 sm:grid-cols-[9rem_minmax(0,1fr)]"
            >
              <dt className="text-slate-500">{term}</dt>
              <dd className="break-words text-slate-900">{value}</dd>
            </div>
          ))}
        </dl>
      </section>
      <NextAction item={item} canRenew={canRenew} />
    </div>
  );
}

function NextAction({ item, canRenew }: { item: Item; canRenew: boolean }) {
  const days = item.days_until_expiry;
  const [tone, Icon, message] =
    item.status === "archived"
      ? ["slate", FileIcon, "This item is archived. No reminders are sent for it."]
      : item.status === "expired"
        ? ["red", AlertIcon, "This item has expired. Renew it to stay compliant."]
        : item.status === "expiring_7" || item.status === "expiring_30"
          ? ["amber", ClockIcon, `${describeDaysLeft(days)}. Start the renewal now.`]
          : item.status === "expiring_90"
            ? ["blue", CalendarIcon, `${describeDaysLeft(days)}. Plan the renewal.`]
            : ["green", CheckCircleIcon, "Nothing to do right now. You'll be reminded in time."];
  return (
    <section
      aria-labelledby="next-action"
      className={clsx(
        "flex flex-col self-start rounded-lg border p-4",
        tone === "red" && "border-red-200 bg-red-50",
        tone === "amber" && "border-amber-200 bg-amber-50",
        tone === "blue" && "border-blue-200 bg-blue-50",
        tone === "green" && "border-green-200 bg-green-50",
        tone === "slate" && "border-slate-200 bg-slate-50",
      )}
    >
      <h2 id="next-action" className="font-semibold">
        Next action
      </h2>
      <p className="mt-2 flex items-start gap-2 text-slate-800">
        <Icon className="mt-0.5 h-5 w-5 shrink-0" />
        {message}
      </p>
      {canRenew && item.status !== "healthy" && (
        <Link
          to={`/items/${item.id}/renew`}
          className="mt-4 rounded-lg bg-brand-600 px-4 py-2.5 text-center font-semibold text-white hover:bg-brand-700"
        >
          Renew now
        </Link>
      )}
    </section>
  );
}

function Placeholder({
  Icon,
  title,
  body,
}: {
  Icon: typeof CloseIcon;
  title: string;
  body: string;
}) {
  return (
    <div className="py-8 text-center">
      <Icon className="mx-auto h-10 w-10 text-slate-400" />
      <p className="mt-3 font-semibold">{title}</p>
      <p className="mt-1 text-sm text-slate-600">{body}</p>
    </div>
  );
}
