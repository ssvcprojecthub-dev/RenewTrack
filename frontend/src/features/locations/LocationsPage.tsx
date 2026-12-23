import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { apiRequest, type LocationItem } from "@/api/workspace";
import { PinIcon, PlusIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";

import { LocationDialog } from "./LocationDialog";

const ROW_BUTTON =
  "rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 disabled:opacity-60";

// US-04
export function LocationsPage() {
  const qc = useQueryClient();
  /** The location being edited, or "new" while adding one. */
  const [editing, setEditing] = useState<LocationItem | "new" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const locations = useQuery({
    queryKey: ["locations"],
    queryFn: () => apiRequest<LocationItem[]>("/api/v1/locations"),
  });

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
      void qc.invalidateQueries();
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not delete location."),
  });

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
        ) : (
          <ul className="divide-y divide-slate-200">
            {locations.data.map((loc) => (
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
                  </div>
                </div>
                <div className="flex gap-2">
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
            ))}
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
    </section>
  );
}
