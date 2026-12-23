import clsx from "clsx";
import { useState, type ReactNode } from "react";
import { Link, useLocation, useParams } from "react-router-dom";

import { ApiRequestError } from "@/api/errors";
import {
  AlertIcon,
  ArchiveIcon,
  CalendarIcon,
  CheckCircleIcon,
  ChevronRightIcon,
  ClockIcon,
  FileIcon,
  SlidersIcon,
} from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { StatusBadge } from "@/components/StatusBadge";
import { Tabs } from "@/components/Tabs";
import { useAuth } from "@/features/auth/AuthProvider";
import { can, canOnItem } from "@/features/auth/permissions";
import { useMe } from "@/features/auth/useMe";
import { CYCLE_LABEL } from "@/lib/recurrence";
import { DocumentsPanel } from "@/features/documents/DocumentsPanel";
import { ItemReminders } from "@/features/reminders/ItemReminders";
import { describeDaysLeft, formatDate } from "@/lib/dates";

import { ArchiveDialog } from "./ArchiveDialog";
import { ItemActivity } from "./ItemActivity";
import { useAcknowledge, useItem, useItemHistory, useItemNames, useSetArchived } from "./api";
import type { ItemDetail } from "./types";

/** What just happened to the item, to confirm it on this page. */
export type RenewedState = {
  created?: boolean;
  updated?: boolean;
  renewedTo?: string;
  failedUploads?: string[];
};

// US-06, US-07, US-09, US-13, US-14: item detail. Renew is two clicks from the dashboard (row → Renew).
export function ItemDetailPage() {
  const { itemId = "" } = useParams();
  const location = useLocation();
  const {
    created,
    updated,
    renewedTo,
    failedUploads = [],
  } = (location.state as RenewedState | null) ?? {};
  const [archiving, setArchiving] = useState(false);
  const [archiveNotice, setArchiveNotice] = useState<string | null>(null);
  const notice =
    archiveNotice ??
    (renewedTo
      ? `Renewed. The new expiry date is ${formatDate(renewedTo)}.`
      : created
        ? "Item added. You can upload its documents below."
        : updated && "Your changes were saved.");
  const { role } = useAuth();
  const userId = useMe().data?.user_id;
  const item = useItem(itemId);
  const archive = useSetArchived(itemId);

  if (item.isPending) {
    return (
      <p aria-busy="true" className="text-slate-600">
        Loading item…
      </p>
    );
  }
  if (!item.data) {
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
  const canRenew = canOnItem(role, userId, "items.renew", data) && !data.archived;
  const canEdit = canOnItem(role, userId, "items.write", data);
  const unarchive = () =>
    archive.mutate(false, {
      onSuccess: () => setArchiveNotice("Item unarchived. It is tracked again."),
    });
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

      {notice && (
        <p
          role="status"
          className="mt-4 flex items-center gap-2 rounded-lg border border-green-200 bg-green-50 px-4 py-3 text-status-healthy"
        >
          <CheckCircleIcon className="h-5 w-5 shrink-0" />
          {notice}
        </p>
      )}

      {failedUploads.length > 0 && (
        <p
          role="alert"
          className="mt-3 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3"
        >
          <AlertIcon className="mt-0.5 h-5 w-5 shrink-0" />
          Not uploaded: {failedUploads.join(", ")}. Add them again under Documents.
        </p>
      )}
      {archive.isError && !archiving && (
        <div className="mt-3">
          <QueryError error={archive.error} onRetry={unarchive} />
        </div>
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
        <div className="flex flex-wrap gap-2">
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
          {canEdit && (
            <button
              type="button"
              onClick={() => {
                archive.reset();
                if (data.archived) unarchive();
                else setArchiving(true);
              }}
              disabled={archive.isPending}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 font-semibold hover:bg-slate-50 disabled:opacity-60"
            >
              <ArchiveIcon className="h-5 w-5" />
              {data.archived ? "Unarchive" : "Archive"}
            </button>
          )}
        </div>
      </div>

      {archiving && (
        <ArchiveDialog
          title={data.title}
          error={archive.error?.message}
          busy={archive.isPending}
          onClose={() => setArchiving(false)}
          onConfirm={() =>
            archive.mutate(true, {
              onSuccess: () => {
                setArchiving(false);
                setArchiveNotice("Item archived. Find it again with “Show archived items”.");
              },
            })
          }
        />
      )}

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
              content: <History itemId={data.id} />,
            },
            {
              id: "documents",
              label: "Documents",
              content: (
                <DocumentsPanel
                  itemId={data.id}
                  canUpload={canOnItem(role, userId, "documents.write", data)}
                  canDelete={canOnItem(role, userId, "documents.delete", data)}
                />
              ),
            },
            {
              id: "reminders",
              label: "Reminders",
              content: <ItemReminders itemId={data.id} canEdit={canEdit} />,
            },
            // The audit log is for owners and admins only (security architecture, section 3).
            ...(can(role, "audit.read")
              ? [{ id: "activity", label: "Activity", content: <ItemActivity itemId={data.id} /> }]
              : []),
          ]}
        />
      </div>
    </section>
  );
}

function Overview({ item, canRenew }: { item: ItemDetail; canRenew: boolean }) {
  const names = useItemNames(item).data;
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
    [
      "Renewal frequency",
      item.cycle_type === "custom" && item.cycle_custom_days
        ? `Every ${item.cycle_custom_days} days`
        : CYCLE_LABEL[item.cycle_type],
    ],
    [
      "Next expiry",
      item.suggested_next_expiry
        ? `${formatDate(item.suggested_next_expiry)} (suggested when you renew)`
        : "You enter it when you renew",
    ],
    ["Issue date", item.issue_date ? formatDate(item.issue_date) : "—"],
    ["Location", names?.location ?? "—"],
    ["Category", names?.category ?? "—"],
    ["Responsible person", names?.responsible ?? "—"],
    ["Issuing authority", item.issuing_authority ?? "—"],
    ["Reference number", item.reference_number ?? "—"],
    ["Tags", item.tags.length ? item.tags.join(", ") : "—"],
    ["Notes", item.notes ? <span className="whitespace-pre-wrap">{item.notes}</span> : "—"],
  ];
  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_20rem]">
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

function NextAction({ item, canRenew }: { item: ItemDetail; canRenew: boolean }) {
  const days = item.days_until_expiry;
  const acknowledge = useAcknowledge(item.id);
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
      {item.status === "expired" &&
        (item.acknowledged_at ? (
          <p role="status" className="mt-4 text-sm text-slate-800">
            <strong className="font-semibold">{item.acknowledged_by_name ?? "Someone"}</strong> said
            on {formatDate(item.acknowledged_at)} that they are working on it.
          </p>
        ) : (
          canRenew && (
            <>
              <button
                type="button"
                onClick={() => acknowledge.mutate()}
                disabled={acknowledge.isPending}
                aria-describedby="acknowledge-hint"
                className="mt-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 font-semibold hover:bg-slate-50 disabled:opacity-60"
              >
                I&apos;m working on it
              </button>
              <p id="acknowledge-hint" className="mt-2 text-sm text-slate-700">
                If the owners have not been told yet, this gives you a few more days.
              </p>
            </>
          )
        ))}
      {acknowledge.isError && (
        <p role="alert" className="mt-2 text-sm font-medium text-status-expired">
          Not saved. {acknowledge.error.message}
        </p>
      )}
    </section>
  );
}

function History({ itemId }: { itemId: string }) {
  const history = useItemHistory(itemId);
  if (history.isPending) {
    return (
      <p aria-busy="true" className="text-slate-600">
        Loading history…
      </p>
    );
  }
  if (history.isError) {
    return <QueryError error={history.error} onRetry={() => void history.refetch()} />;
  }
  return (
    <ol
      aria-label="Renewal history"
      className="divide-y divide-slate-200 rounded-lg border border-slate-200"
    >
      {history.data.map((cycle) => (
        <li key={cycle.id} className="flex flex-wrap items-center justify-between gap-2 p-4">
          <div>
            <p className="font-medium">
              Expiry date <time dateTime={cycle.expiry_date}>{formatDate(cycle.expiry_date)}</time>
            </p>
            <p className="text-sm text-slate-500">
              {cycle.issue_date ? `Issued ${formatDate(cycle.issue_date)}` : "No issue date"}
              {cycle.renewed_at && ` · Renewed ${formatDate(cycle.renewed_at)}`}
              {cycle.renewed_by_name && ` by ${cycle.renewed_by_name}`}
            </p>
          </div>
          <span
            className={clsx(
              "rounded-md border px-2 py-0.5 text-sm font-medium",
              cycle.is_current
                ? "border-blue-200 bg-blue-50 text-brand-700"
                : "border-slate-200 bg-slate-50 text-slate-600",
            )}
          >
            {cycle.is_current ? "Current cycle" : "Renewed"}
          </span>
        </li>
      ))}
    </ol>
  );
}
