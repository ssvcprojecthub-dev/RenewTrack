import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { apiRequest, type LocationItem, type Template } from "@/api/workspace";
import { CheckCircleIcon, LayersIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { useAuth } from "@/features/auth/AuthProvider";
import { can } from "@/features/auth/permissions";

// US-10
export function OnboardingPage() {
  const { role } = useAuth();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [locationId, setLocationId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [applied, setApplied] = useState<string | null>(null);
  const locSelectId = useId();

  const locations = useQuery({
    queryKey: ["locations"],
    queryFn: () => apiRequest<LocationItem[]>("/api/v1/locations"),
  });
  const templates = useQuery({
    queryKey: ["templates"],
    queryFn: () => apiRequest<Template[]>("/api/v1/templates"),
  });

  const effectiveLoc = locationId || locations.data?.[0]?.id || "";

  const apply = useMutation({
    mutationFn: (templateId: string) =>
      apiRequest<{ created_count: number }>(`/api/v1/templates/${templateId}/apply`, {
        method: "POST",
        body: JSON.stringify({ location_id: effectiveLoc }),
      }),
    onSuccess: (res) => {
      setError(null);
      setApplied(`Created ${res.created_count} compliance items from template.`);
      void qc.invalidateQueries({ queryKey: ["items"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not apply template."),
  });

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-5xl">
      <p className="text-sm font-medium text-slate-500">Onboarding</p>
      <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
        Industry templates
      </h1>
      <p className="mt-1 text-slate-600">
        Jump-start your compliance checklist with prebuilt licences, permits and renewals.
      </p>

      {locations.data?.length === 0 && (
        <p className="mt-5 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-status-exp30">
          {can(role, "locations.manage") ? (
            <>
              You need a location first.{" "}
              <Link to="/locations" className="font-semibold underline">
                Create a location
              </Link>
            </>
          ) : (
            "You aren't assigned to a location yet. Ask an owner or admin to add you to one."
          )}
        </p>
      )}

      {(locations.data?.length ?? 0) > 0 && (
        <div className="mt-5 max-w-sm">
          <label htmlFor={locSelectId} className="block text-sm font-medium text-slate-700">
            Target location
          </label>
          <select
            id={locSelectId}
            value={effectiveLoc}
            onChange={(e) => setLocationId(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            {(locations.data ?? []).map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}
              </option>
            ))}
          </select>
        </div>
      )}

      {applied && (
        <div
          role="status"
          className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-green-200 bg-green-50 p-4 text-sm text-status-healthy"
        >
          <span className="flex items-center gap-2 font-medium">
            <CheckCircleIcon className="h-4 w-4" />
            {applied}
          </span>
          <button
            type="button"
            onClick={() => navigate("/items")}
            className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
          >
            View items
          </button>
        </div>
      )}
      {error && (
        <p
          role="alert"
          className="mt-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm font-medium text-status-expired"
        >
          {error}
        </p>
      )}

      <div className="mt-6 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
        {templates.isPending ? (
          <p className="text-slate-600">Loading templates…</p>
        ) : templates.isError ? (
          <div className="md:col-span-2 lg:col-span-3">
            <QueryError error={templates.error} onRetry={() => void templates.refetch()} />
          </div>
        ) : (
          templates.data.map((tpl) => (
            <article
              key={tpl.id}
              className="flex flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
            >
              <span className="grid h-10 w-10 place-items-center rounded-lg bg-brand-50 text-brand-700">
                <LayersIcon className="h-5 w-5" />
              </span>
              <h2 className="mt-3 text-lg font-semibold text-slate-900">{tpl.name}</h2>
              <p className="mt-1 text-sm text-slate-600">{tpl.description}</p>
              <p className="mt-3 text-xs font-medium text-slate-500">
                {tpl.items.length} compliance {tpl.items.length === 1 ? "item" : "items"}
              </p>
              <ul className="mt-2 space-y-1 text-xs text-slate-700">
                {tpl.items.slice(0, 4).map((it) => (
                  <li key={it.id}>• {it.title}</li>
                ))}
                {tpl.items.length > 4 && (
                  <li className="text-slate-500">+ {tpl.items.length - 4} more</li>
                )}
              </ul>
              <button
                type="button"
                disabled={!effectiveLoc || apply.isPending}
                onClick={() => apply.mutate(tpl.id)}
                className="mt-auto w-full rounded-lg bg-brand-600 px-4 py-2 pt-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
              >
                Apply template
              </button>
            </article>
          ))
        )}
      </div>
    </section>
  );
}
