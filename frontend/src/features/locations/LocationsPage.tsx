import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest, type LocationItem, type Member, type OrgInfo } from "@/api/workspace";
import {
  ArrowRightIcon,
  CloseIcon,
  PinIcon,
  PlusIcon,
  SearchIcon,
  UsersIcon,
} from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { useDashboardSummary, useItems } from "@/features/items/api";
import { itemsListHref } from "@/features/items/filters";
import { ItemRows } from "@/features/items/ItemRows";
import type { DashboardSummary } from "@/features/items/types";

import { LocationDialog } from "./LocationDialog";

const ROW_BUTTON =
  "rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 disabled:opacity-60";

type StatusFilter = "all" | "attention" | "healthy" | "empty";

// US-04
export function LocationsPage() {
  const qc = useQueryClient();
  /** The location being edited, or "new" while adding one. */
  const [editing, setEditing] = useState<LocationItem | "new" | null>(null);
  const [viewing, setViewing] = useState<LocationItem | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const locations = useQuery({
    queryKey: ["locations"],
    queryFn: () => apiRequest<LocationItem[]>("/api/v1/locations"),
  });

  const members = useQuery({
    queryKey: ["org-members"],
    queryFn: () => apiRequest<Member[]>("/api/v1/org/members"),
    retry: false,
  });

  const org = useQuery({
    queryKey: ["org"],
    queryFn: () => apiRequest<OrgInfo>("/api/v1/org"),
    retry: false,
  });

  const summary = useDashboardSummary();

  function start(next: LocationItem | "new") {
    setError(null);
    setNotice(null);
    setEditing(next);
  }

  const remove = useMutation({
    mutationFn: (loc: LocationItem) =>
      apiRequest<void>(`/api/v1/locations/${loc.id}`, { method: "DELETE" }),
    onSuccess: (_, loc) => {
      setNotice(`${loc.name} was deleted.`);
      if (viewing?.id === loc.id) setViewing(null);
      void qc.invalidateQueries();
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not delete location."),
  });

  const managerById = useMemo(() => {
    const map = new Map<string, Member>();
    if (Array.isArray(members.data)) {
      for (const m of members.data) {
        if (m?.id) map.set(m.id, m);
      }
    }
    return map;
  }, [members.data]);

  const summaryByLocation = useMemo(() => {
    const map = new Map<string, DashboardSummary["locations"][number]>();
    for (const row of summary.data?.locations ?? []) {
      map.set(row.location_id, row);
    }
    return map;
  }, [summary.data]);

  const filteredLocations = useMemo(() => {
    const list = locations.data ?? [];
    const term = search.trim().toLowerCase();
    return list.filter((loc) => {
      if (term) {
        const managerName = loc.manager_membership_id
          ? (managerById.get(loc.manager_membership_id)?.name ?? "")
          : "";
        const haystack = [loc.name, loc.address ?? "", loc.timezone, managerName]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(term)) return false;
      }
      if (statusFilter !== "all") {
        const locSummary = summaryByLocation.get(loc.id);
        const expired = locSummary?.counts.expired ?? 0;
        const dueSoon =
          (locSummary?.counts.expiring_7 ?? 0) + (locSummary?.counts.expiring_30 ?? 0);
        const active = locSummary?.total_active ?? 0;
        if (statusFilter === "attention" && expired + dueSoon === 0) return false;
        if (statusFilter === "healthy" && (active === 0 || expired + dueSoon > 0)) return false;
        if (statusFilter === "empty" && active > 0) return false;
      }
      return true;
    });
  }, [locations.data, search, statusFilter, managerById, summaryByLocation]);

  const orgData = org.data && !Array.isArray(org.data) && "plan" in org.data ? org.data : null;
  const isFreePlan = orgData?.plan === "free";
  const locationCount = locations.data?.length ?? 0;

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-5xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-slate-500">Workspace</p>
          <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
            Locations
          </h1>
          <p className="mt-1 max-w-2xl text-slate-600">
            Your branches, offices, clinics or stores. Choose who works where under{" "}
            <Link to="/team" className="font-medium text-brand-600 hover:text-brand-700">
              Users &amp; Roles
            </Link>
            .
          </p>
        </div>
        <button
          type="button"
          onClick={() => start("new")}
          className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
        >
          <PlusIcon className="h-4 w-4" />
          Add location
        </button>
      </div>

      {isFreePlan && locations.data && (
        <div
          aria-label="Plan location capacity"
          className={clsx(
            "mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border px-4 py-3 text-sm",
            locationCount >= 1
              ? "border-amber-200 bg-amber-50 text-amber-900"
              : "border-slate-200 bg-white text-slate-700",
          )}
        >
          <span>
            <strong>Free plan:</strong> {locationCount} of 1 location used.
          </span>
          {locationCount >= 1 && (
            <span className="text-xs font-medium text-amber-800">
              Location limit reached — upgrade your plan to add more.
            </span>
          )}
        </div>
      )}

      {error && (
        <p
          role="alert"
          className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-status-expired"
        >
          {error}
        </p>
      )}
      {notice && (
        <p
          role="status"
          className="mt-4 rounded-lg border border-green-200 bg-green-50 px-4 py-3 text-sm font-medium text-status-healthy"
        >
          {notice}
        </p>
      )}

      {locations.data && locations.data.length > 0 && (
        <div className="mt-6 flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <SearchIcon className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              aria-label="Search locations"
              placeholder="Search by name, address, time zone or manager…"
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm focus:border-brand-600"
            />
          </div>
          <select
            aria-label="Filter by renewal status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as StatusFilter)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-brand-600 sm:w-52"
          >
            <option value="all">All locations</option>
            <option value="attention">Needs attention (expired / 30d)</option>
            <option value="healthy">On track (no urgent items)</option>
            <option value="empty">No active items</option>
          </select>
        </div>
      )}

      <div className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        {locations.isPending ? (
          <p className="p-6 text-slate-600">Loading locations…</p>
        ) : locations.isError ? (
          <div className="p-5">
            <QueryError error={locations.error} onRetry={() => void locations.refetch()} />
          </div>
        ) : locations.data.length === 0 ? (
          <div className="p-8 text-center">
            <PinIcon className="mx-auto h-10 w-10 text-slate-400" />
            <p className="mt-2 font-medium text-slate-800">No locations yet</p>
            <p className="mt-1 text-sm text-slate-600">
              Add your first location before creating compliance items.
            </p>
          </div>
        ) : filteredLocations.length === 0 ? (
          <div className="p-8 text-center">
            <p className="font-medium text-slate-800">No locations match your filters</p>
            <button
              type="button"
              onClick={() => {
                setSearch("");
                setStatusFilter("all");
              }}
              className="mt-3 text-sm font-semibold text-brand-600 hover:underline"
            >
              Clear search and filters
            </button>
          </div>
        ) : (
          <ul className="divide-y divide-slate-200">
            {filteredLocations.map((loc) => {
              const manager = loc.manager_membership_id
                ? managerById.get(loc.manager_membership_id)
                : undefined;
              const locSummary = summaryByLocation.get(loc.id);
              const expired = locSummary?.counts.expired ?? 0;
              const due30 =
                (locSummary?.counts.expiring_7 ?? 0) + (locSummary?.counts.expiring_30 ?? 0);
              const totalActive = locSummary?.total_active ?? 0;

              return (
                <li key={loc.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                  <div className="flex min-w-0 items-start gap-3">
                    <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-brand-50 text-brand-700">
                      <PinIcon className="h-4 w-4" />
                    </span>
                    <div className="min-w-0">
                      <p className="break-words font-semibold text-slate-900">{loc.name}</p>
                      <p className="break-words text-sm text-slate-600">
                        {loc.address || "No address"} · {loc.timezone.replaceAll("_", " ")}
                      </p>
                      <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                        <span className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                          <UsersIcon className="h-3.5 w-3.5 text-slate-500" />
                          {manager ? `Manager: ${manager.name}` : "Manager: Unassigned"}
                        </span>
                        {locSummary && (
                          <>
                            <span className="rounded-md bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                              {totalActive} active {totalActive === 1 ? "item" : "items"}
                            </span>
                            {expired > 0 && (
                              <span className="rounded-md bg-red-50 px-2 py-0.5 font-semibold text-status-expired">
                                {expired} expired
                              </span>
                            )}
                            {due30 > 0 && (
                              <span className="rounded-md bg-amber-50 px-2 py-0.5 font-semibold text-amber-800">
                                {due30} due in 30d
                              </span>
                            )}
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      aria-label={`View details for ${loc.name}`}
                      onClick={() => setViewing(loc)}
                      className={`${ROW_BUTTON} hover:bg-slate-50`}
                    >
                      Details
                    </button>
                    <Link
                      to={itemsListHref({ location_id: loc.id })}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-brand-700 hover:bg-brand-50"
                    >
                      View items
                      <ArrowRightIcon className="h-3.5 w-3.5" />
                    </Link>
                    <button
                      type="button"
                      aria-label={`Edit ${loc.name}`}
                      onClick={() => start(loc)}
                      className={`${ROW_BUTTON} hover:bg-slate-50`}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      aria-label={`Delete ${loc.name}`}
                      disabled={remove.isPending}
                      onClick={() => {
                        setError(null);
                        setNotice(null);
                        if (window.confirm(`Delete location "${loc.name}"?`)) remove.mutate(loc);
                      }}
                      className={`${ROW_BUTTON} hover:bg-red-50 hover:text-status-expired`}
                    >
                      Delete
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {editing && (
        <LocationDialog
          location={editing === "new" ? undefined : editing}
          onClose={() => setEditing(null)}
          onSaved={(saved) => {
            setNotice(editing === "new" ? `${saved.name} was added.` : `${saved.name} was saved.`);
            setEditing(null);
            // The name and time zone also show in items, the dashboard and the calendar.
            void qc.invalidateQueries();
          }}
        />
      )}

      {viewing && (
        <LocationDetailsDialog
          location={viewing}
          manager={
            viewing.manager_membership_id
              ? managerById.get(viewing.manager_membership_id)
              : undefined
          }
          summary={summaryByLocation.get(viewing.id)}
          onClose={() => setViewing(null)}
        />
      )}
    </section>
  );
}

function LocationDetailsDialog({
  location,
  manager,
  summary,
  onClose,
}: {
  location: LocationItem;
  manager?: Member;
  summary?: DashboardSummary["locations"][number];
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const itemsQuery = useItems({ location_id: location.id, page_size: 25 });

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);

  const items = itemsQuery.data?.data ?? [];

  return (
    <dialog
      ref={ref}
      aria-labelledby="location-detail-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="w-[calc(100%-2rem)] max-w-3xl rounded-2xl p-0 shadow-xl backdrop:bg-slate-900/50"
    >
      <div className="space-y-5 p-6">
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 pb-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Location details
            </p>
            <h2 id="location-detail-title" className="mt-1 text-xl font-semibold text-slate-900">
              {location.name}
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              {location.address || "No address"} · {location.timezone.replaceAll("_", " ")}
            </p>
            <p className="mt-1 text-sm text-slate-600">
              Manager:{" "}
              <strong>{manager ? `${manager.name} (${manager.role})` : "Unassigned"}</strong>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close location details"
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          >
            <CloseIcon className="h-5 w-5" />
          </button>
        </div>

        {summary && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {[
              ["Active", summary.total_active, "text-slate-900"],
              ["Expired", summary.counts.expired, "text-status-expired"],
              ["7 days", summary.counts.expiring_7, "text-amber-800"],
              ["30 days", summary.counts.expiring_30, "text-amber-700"],
              ["Healthy", summary.counts.healthy, "text-status-healthy"],
            ].map(([label, count, color]) => (
              <div
                key={String(label)}
                className="rounded-xl border border-slate-200 bg-slate-50 p-3"
              >
                <p className="text-xs font-medium text-slate-500">{label}</p>
                <p className={clsx("mt-1 text-lg font-semibold tabular-nums", color)}>{count}</p>
              </div>
            ))}
          </div>
        )}

        <div>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-base font-semibold text-slate-900">Associated renewals</h3>
            <Link
              to={itemsListHref({ location_id: location.id })}
              onClick={onClose}
              className="inline-flex items-center gap-1 text-sm font-semibold text-brand-600 hover:text-brand-700"
            >
              Open in Items
              <ArrowRightIcon className="h-4 w-4" />
            </Link>
          </div>

          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
            {itemsQuery.isPending ? (
              <p className="p-5 text-sm text-slate-600">Loading associated renewals…</p>
            ) : itemsQuery.isError ? (
              <div className="p-4">
                <QueryError error={itemsQuery.error} onRetry={() => void itemsQuery.refetch()} />
              </div>
            ) : items.length === 0 ? (
              <p className="p-6 text-center text-sm text-slate-600">
                No compliance items or renewals at this location yet.
              </p>
            ) : (
              <ItemRows items={items} />
            )}
          </div>
        </div>
      </div>
    </dialog>
  );
}
