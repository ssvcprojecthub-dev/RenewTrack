import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { useId, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import {
  apiRequest,
  type LocationItem,
  type Member,
  type Template,
  type TemplateItem,
} from "@/api/workspace";
import { AlertIcon, ArrowLeftIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { useAuth } from "@/features/auth/AuthProvider";
import type { Me } from "@/features/auth/fetchMe";
import { canLookAfter } from "@/features/auth/permissions";
import { useMe } from "@/features/auth/useMe";
import type { CycleType } from "@/features/items/types";
import { CYCLE_LABEL } from "@/lib/recurrence";

import { Disclaimer } from "./OnboardingPage";

export type Added = { count: number; locationId: string; locationName: string };
type Props = { templateId: string; onAdded: (result: Added) => void };

/** Choose what to take from a template, and enter the dates (US-10). */
export function TemplateReview(props: Props) {
  const me = useMe();
  const locations = useQuery({
    queryKey: ["locations"],
    queryFn: () => apiRequest<LocationItem[]>("/api/v1/locations"),
  });
  const members = useQuery({
    queryKey: ["org-members"],
    queryFn: () => apiRequest<Member[]>("/api/v1/org/members"),
  });
  const failed = [me, locations, members].find((q) => q.isError && !q.data);
  if (failed) return <QueryError error={failed.error} onRetry={() => void failed.refetch()} />;
  if (!me.data || !locations.data || !members.data) return <Loading />;
  return <Review {...props} me={me.data} locations={locations.data} members={members.data} />;
}

const Loading = () => (
  <p aria-busy="true" className="text-slate-600">
    Loading…
  </p>
);

type Choice = { chosen: boolean; expiry: string };
const NONE: Choice = { chosen: false, expiry: "" };

function Review({
  templateId,
  onAdded,
  me,
  locations,
  members,
}: Props & { me: Me; locations: LocationItem[]; members: Member[] }) {
  const { role } = useAuth();
  const qc = useQueryClient();
  const id = useId();
  const form = useRef<HTMLFormElement>(null);

  /** Who may be chosen. Staff can only add items for themselves; the API enforces all of this. */
  const peopleAt = (location: string) =>
    members.filter(
      (m) => canLookAfter(m, location) && (role !== "staff" || m.user_id === me.user_id),
    );
  const [locationId, setLocationId] = useState(locations.length === 1 ? locations[0].id : "");
  const people = locationId ? peopleAt(locationId) : [];
  const [wantedPerson, setPerson] = useState(me.user_id);
  const personId = people.some((m) => m.user_id === wantedPerson) ? wantedPerson : "";
  const [choices, setChoices] = useState<Record<string, Choice>>({});
  const [checked, setChecked] = useState(false); // show what is missing only after a try

  const template = useQuery({
    queryKey: ["templates", templateId, locationId],
    queryFn: () =>
      apiRequest<Template>(
        `/api/v1/templates/${templateId}${locationId ? `?location_id=${locationId}` : ""}`,
      ),
    placeholderData: keepPreviousData,
    staleTime: 0, // it says what the location already has
  });

  const change = (itemId: string, to: Partial<Choice>) =>
    setChoices((all) => ({ ...all, [itemId]: { ...NONE, ...all[itemId], ...to } }));

  const items = template.data?.items ?? [];
  const chosen = items.filter((i) => choices[i.id]?.chosen);

  const add = useMutation({
    mutationFn: () =>
      apiRequest<{ created_count: number }>(`/api/v1/templates/${templateId}/apply`, {
        method: "POST",
        body: JSON.stringify({
          location_id: locationId,
          responsible_user_id: personId,
          items: chosen.map((i) => ({
            template_item_id: i.id,
            expiry_date: choices[i.id].expiry,
          })),
        }),
      }),
    onSuccess: (result) => {
      for (const key of ["items", "calendar", "categories", "templates"]) {
        void qc.invalidateQueries({ queryKey: [key] });
      }
      const locationName = locations.find((l) => l.id === locationId)?.name ?? "";
      onAdded({ count: result.created_count, locationId, locationName });
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    add.reset();
    setChecked(true);
    const missing = !locationId
      ? "location"
      : !personId
        ? "person"
        : chosen.find((i) => !choices[i.id].expiry)?.id;
    if (missing) {
      const input = form.current?.elements.namedItem(missing);
      if (input instanceof HTMLElement) input.focus();
    } else if (chosen.length > 0) add.mutate();
  }

  if (template.isError) {
    return <QueryError error={template.error} onRetry={() => void template.refetch()} />;
  }
  if (!template.data) return <Loading />;
  const select = "mt-1 w-full rounded-lg border bg-white px-3 py-2 text-sm disabled:bg-slate-50";
  const problem = (field: string, missing: boolean, text: string) =>
    checked && missing ? <Problem id={`${id}-${field}-error`}>{text}</Problem> : null;
  const invalid = (field: string, missing: boolean) =>
    checked && missing ? { "aria-invalid": true, "aria-describedby": `${id}-${field}-error` } : {};

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-3xl">
      <Link
        to="/onboarding"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
      >
        <ArrowLeftIcon className="h-4 w-4" />
        All templates
      </Link>
      <h1 id="page-title" className="mt-3 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
        {template.data.name}
      </h1>
      <p className="mt-1 text-slate-600">
        Enter the expiry date from each document you have, even if it has passed. Leave out what
        does not apply to you.
      </p>
      <Disclaimer />

      <form ref={form} noValidate onSubmit={onSubmit} className="mt-6 space-y-5">
        <div className="grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:grid-cols-2">
          <div>
            <label htmlFor={`${id}-location`} className="block text-sm font-medium text-slate-700">
              Location
            </label>
            <select
              id={`${id}-location`}
              name="location"
              value={locationId}
              onChange={(e) => setLocationId(e.target.value)}
              className={clsx(select, "border-slate-300")}
              {...invalid("location", !locationId)}
            >
              <option value="">Choose a location</option>
              {locations.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name}
                </option>
              ))}
            </select>
            {problem("location", !locationId, "Choose a location.")}
          </div>
          <div>
            <label htmlFor={`${id}-person`} className="block text-sm font-medium text-slate-700">
              Responsible person
            </label>
            <select
              id={`${id}-person`}
              name="person"
              value={personId}
              disabled={!locationId}
              onChange={(e) => setPerson(e.target.value)}
              className={clsx(select, "border-slate-300")}
              {...invalid("person", Boolean(locationId) && !personId)}
            >
              <option value="">{locationId ? "Choose a person" : "Choose a location first"}</option>
              {people.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {m.name} ({m.email})
                </option>
              ))}
            </select>
            {problem("person", Boolean(locationId) && !personId, "Choose who is responsible.")}
          </div>
        </div>

        <ul
          aria-label="Suggested items"
          className="divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white shadow-sm"
        >
          {items.map((item) => (
            <Suggestion
              key={item.id}
              item={item}
              choice={choices[item.id] ?? NONE}
              alreadyThere={Boolean(locationId) && item.already_there}
              showProblem={checked}
              onChange={(to) => change(item.id, to)}
            />
          ))}
        </ul>

        {add.isError && (
          <p
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-status-expired"
          >
            Nothing was added. {add.error.message}
          </p>
        )}
        <div className="flex flex-wrap items-center justify-end gap-3">
          {chosen.length === 0 && (
            <p role={checked ? "alert" : undefined} className="text-sm text-slate-600">
              Enter a date to choose an item.
            </p>
          )}
          <button
            type="submit"
            disabled={add.isPending}
            className="rounded-lg bg-brand-600 px-5 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
          >
            {add.isPending
              ? "Adding…"
              : chosen.length === 0
                ? "Add items"
                : `Add ${chosen.length} ${chosen.length === 1 ? "item" : "items"}`}
          </button>
        </div>
      </form>
    </section>
  );
}

function Problem({ id, children }: { id: string; children: string }) {
  return (
    <p id={id} className="mt-1.5 flex items-center gap-1 text-xs font-medium text-status-expired">
      <AlertIcon className="h-3.5 w-3.5 shrink-0" />
      {children}
    </p>
  );
}

function Suggestion({
  item,
  choice,
  alreadyThere,
  showProblem,
  onChange,
}: {
  item: TemplateItem;
  choice: Choice;
  alreadyThere: boolean;
  showProblem: boolean;
  onChange: (to: Partial<Choice>) => void;
}) {
  const id = useId();
  const missing = showProblem && choice.chosen && !choice.expiry;
  return (
    <li className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3 p-4">
      <div className="flex min-w-0 flex-1 basis-60 items-start gap-3">
        <input
          id={`${id}-chosen`}
          type="checkbox"
          checked={choice.chosen}
          onChange={(e) => onChange({ chosen: e.target.checked })}
          aria-describedby={`${id}-about`}
          className="mt-1 h-4 w-4 shrink-0 accent-brand-600"
        />
        <div className="min-w-0">
          <label htmlFor={`${id}-chosen`} className="font-medium text-slate-900">
            {item.title}
          </label>
          <div id={`${id}-about`} className="text-sm text-slate-600">
            <p>
              {item.category} · {CYCLE_LABEL[item.default_cycle as CycleType]}
            </p>
            {item.hint && <p>{item.hint}</p>}
            {alreadyThere && (
              <p className="font-medium text-status-exp30">This location already has this item.</p>
            )}
          </div>
        </div>
      </div>
      <div>
        <label htmlFor={`${id}-expiry`} className="block text-xs font-medium text-slate-600">
          Expiry date<span className="sr-only"> of {item.title}</span>
        </label>
        <input
          id={`${id}-expiry`}
          name={item.id}
          type="date"
          value={choice.expiry}
          onChange={(e) =>
            onChange({ expiry: e.target.value, ...(e.target.value ? { chosen: true } : {}) })
          }
          aria-invalid={missing || undefined}
          aria-describedby={missing ? `${id}-expiry-error` : undefined}
          className={clsx(
            "mt-1 rounded-lg border bg-white px-3 py-2 text-sm",
            missing ? "border-status-expired" : "border-slate-300",
          )}
        />
        {missing && <Problem id={`${id}-expiry-error`}>Enter the expiry date.</Problem>}
      </div>
    </li>
  );
}
