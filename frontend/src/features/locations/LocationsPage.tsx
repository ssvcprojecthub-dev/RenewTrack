import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { apiRequest, type LocationItem } from "@/api/workspace";
import { PinIcon, PlusIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";

const TIMEZONES = [
  "UTC",
  "Asia/Kolkata",
  "America/New_York",
  "America/Chicago",
  "America/Los_Angeles",
  "Europe/London",
  "Europe/Berlin",
  "Asia/Singapore",
  "Australia/Sydney",
];

// US-04
export function LocationsPage() {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [timezone, setTimezone] = useState(
    Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
  );
  const [error, setError] = useState<string | null>(null);
  const nameId = useId();
  const addrId = useId();
  const tzId = useId();

  const locations = useQuery({
    queryKey: ["locations"],
    queryFn: () => apiRequest<LocationItem[]>("/api/v1/locations"),
  });

  const create = useMutation({
    mutationFn: () =>
      apiRequest<LocationItem>("/api/v1/locations", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), address: address.trim() || null, timezone }),
      }),
    onSuccess: () => {
      setName("");
      setAddress("");
      setError(null);
      void qc.invalidateQueries({ queryKey: ["locations"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not add location."),
  });

  const remove = useMutation({
    mutationFn: (id: string) => apiRequest<void>(`/api/v1/locations/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setError(null);
      void qc.invalidateQueries({ queryKey: ["locations"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not delete location."),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (name.trim().length < 2) {
      setError("Enter a location name (at least 2 characters).");
      return;
    }
    create.mutate();
  }

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-5xl">
      <p className="text-sm font-medium text-slate-500">Workspace</p>
      <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
        Locations
      </h1>
      <p className="mt-1 text-slate-600">
        Add your branches, offices, clinics or stores. Expiry dates are calculated in each
        location&apos;s timezone.
      </p>

      <form
        onSubmit={onSubmit}
        className="mt-6 grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:grid-cols-[1fr_1fr_12rem_auto] sm:items-end"
      >
        <div>
          <label htmlFor={nameId} className="block text-sm font-medium text-slate-700">
            Location name
          </label>
          <input
            id={nameId}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Main Clinic"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-600"
          />
        </div>
        <div>
          <label htmlFor={addrId} className="block text-sm font-medium text-slate-700">
            Address (optional)
          </label>
          <input
            id={addrId}
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="123 High Street"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-600"
          />
        </div>
        <div>
          <label htmlFor={tzId} className="block text-sm font-medium text-slate-700">
            Timezone
          </label>
          <select
            id={tzId}
            value={TIMEZONES.includes(timezone) ? timezone : "UTC"}
            onChange={(e) => setTimezone(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-brand-600"
          >
            {TIMEZONES.map((tz) => (
              <option key={tz} value={tz}>
                {tz}
              </option>
            ))}
          </select>
        </div>
        <button
          type="submit"
          disabled={create.isPending}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
        >
          <PlusIcon className="h-4 w-4" />
          Add
        </button>
      </form>

      {error && (
        <p
          role="alert"
          className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-status-expired"
        >
          {error}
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
              Add your first location above before creating compliance items.
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-slate-200">
            {locations.data.map((loc) => (
              <li key={loc.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                <div className="flex items-start gap-3">
                  <span className="grid h-9 w-9 place-items-center rounded-lg bg-brand-50 text-brand-700">
                    <PinIcon className="h-4 w-4" />
                  </span>
                  <div>
                    <p className="font-semibold text-slate-900">{loc.name}</p>
                    <p className="text-sm text-slate-600">
                      {loc.address || "No address"} · {loc.timezone}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    if (window.confirm(`Delete location "${loc.name}"?`)) remove.mutate(loc.id);
                  }}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-red-50 hover:text-status-expired"
                >
                  Delete
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
