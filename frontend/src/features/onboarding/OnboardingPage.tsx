import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { apiRequest, type LocationItem, type Template } from "@/api/workspace";
import { CheckCircleIcon, LayersIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { useAuth } from "@/features/auth/AuthProvider";
import { can } from "@/features/auth/permissions";

import { TemplateReview, type Added } from "./TemplateReview";

/** Choose an industry template, then what to take from it (US-10). */
export function OnboardingPage() {
  const { role } = useAuth();
  const [params, setParams] = useSearchParams();
  const [added, setAdded] = useState<Added | null>(null);
  const addedRef = useRef<HTMLDivElement>(null);
  const chosenId = params.get("template");

  const locations = useQuery({
    queryKey: ["locations"],
    queryFn: () => apiRequest<LocationItem[]>("/api/v1/locations"),
  });
  const templates = useQuery({
    queryKey: ["templates"],
    queryFn: () => apiRequest<Template[]>("/api/v1/templates"),
  });
  useEffect(() => {
    if (added && !chosenId) addedRef.current?.focus(); // the form that had the focus is gone
  }, [added, chosenId]);

  if (chosenId) {
    return (
      <TemplateReview
        key={chosenId}
        templateId={chosenId}
        onAdded={(result) => {
          setAdded(result);
          setParams({}, { replace: true });
        }}
      />
    );
  }
  const failed = [templates, locations].find((q) => q.isError);
  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-5xl">
      <p className="text-sm font-medium text-slate-500">Onboarding</p>
      <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
        Industry templates
      </h1>
      <p className="mt-1 text-slate-600">
        Start from the licences, permits and checks that are common in your industry. You choose
        which ones apply to you.
      </p>
      <Disclaimer />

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

      {added && (
        <div
          ref={addedRef}
          tabIndex={-1}
          role="status"
          className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-green-200 bg-green-50 p-4 text-sm text-status-healthy"
        >
          <span className="flex items-center gap-2 font-medium">
            <CheckCircleIcon className="h-4 w-4 shrink-0" />
            {added.count === 1 ? "1 item was" : `${added.count} items were`} added at{" "}
            {added.locationName}.
          </span>
          <Link
            to={`/items?location_id=${added.locationId}`}
            className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
          >
            View items
          </Link>
        </div>
      )}

      {failed ? (
        <div className="mt-6">
          <QueryError error={failed.error} onRetry={() => void failed.refetch()} />
        </div>
      ) : !templates.data || !locations.data ? (
        <p aria-busy="true" className="mt-6 text-slate-600">
          Loading templates…
        </p>
      ) : templates.data.length === 0 ? (
        <p className="mt-6 text-slate-600">There are no templates yet.</p>
      ) : (
        <ul aria-label="Templates" className="mt-6 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {templates.data.map((tpl) => (
            <li
              key={tpl.id}
              className="flex flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
            >
              <span className="grid h-10 w-10 place-items-center rounded-lg bg-brand-50 text-brand-700">
                <LayersIcon className="h-5 w-5" />
              </span>
              <h2 className="mt-3 text-lg font-semibold text-slate-900">{tpl.name}</h2>
              <p className="mt-1 text-sm text-slate-600">{tpl.description}</p>
              <ul className="mb-4 mt-3 list-disc space-y-1 pl-5 text-sm text-slate-700">
                {tpl.items.slice(0, 4).map((it) => (
                  <li key={it.id}>{it.title}</li>
                ))}
                {tpl.items.length > 4 && <li>{tpl.items.length - 4} more</li>}
              </ul>
              {locations.data.length > 0 && (
                <Link
                  to={`/onboarding?template=${tpl.id}`}
                  aria-label={`Choose items for ${tpl.name}`}
                  className="mt-auto rounded-lg bg-brand-600 px-4 py-2 text-center text-sm font-semibold text-white hover:bg-brand-700"
                >
                  Choose items
                </Link>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function Disclaimer() {
  return (
    <p className="mt-3 text-sm text-slate-600">
      These lists are a starting point, not legal advice. What you need depends on your region and
      your business, so check with your authority or adviser.
    </p>
  );
}
