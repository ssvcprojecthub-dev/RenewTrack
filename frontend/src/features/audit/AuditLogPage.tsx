import { keepPreviousData, useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { useId } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import {
  apiRequest,
  type AuditEntry,
  type Category,
  type LocationItem,
  type Member,
} from "@/api/workspace";
import { FilterSelect } from "@/components/FilterSelect";
import { Pagination } from "@/components/Pagination";
import { QueryError } from "@/components/QueryError";

import { describeChanges, describeEvent } from "./describe";

const AREAS = [
  { id: "items", name: "Items" },
  { id: "documents", name: "Documents" },
  { id: "sign_in", name: "Sign-ins and passwords" },
  { id: "team", name: "Team and invitations" },
  { id: "locations", name: "Locations" },
  { id: "settings", name: "Settings" },
];
const FILTERS = ["area", "actor_user_id", "date_from", "date_to"] as const;
type Filter = (typeof FILTERS)[number];

/** Read only what this page offers, so a damaged link shows a list and not an error. */
function parse(params: URLSearchParams) {
  const filters: Partial<Record<Filter, string>> = {};
  const read = (key: Filter, valid: (value: string) => boolean) => {
    const value = params.get(key);
    if (value && valid(value)) filters[key] = value;
  };
  const isDate = (v: string) => /^(20|21)\d\d-\d\d-\d\d$/.test(v) && !isNaN(Date.parse(v));
  read("area", (v) => AREAS.some((a) => a.id === v));
  read("actor_user_id", (v) => /^[0-9a-f-]{36}$/i.test(v));
  read("date_from", isDate);
  read("date_to", isDate);
  const page = params.get("page") ?? "";
  return { filters, page: /^[1-9]\d{0,5}$/.test(page) ? Number(page) : 1 };
}

// US-26. Reads its filters from the URL, so a view can be reloaded and shared.
export function AuditLogPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const id = useId();
  const { filters, page } = parse(params);
  const wrongOrder = Boolean(
    filters.date_from && filters.date_to && filters.date_from > filters.date_to,
  );

  const query = (changes: Partial<Record<Filter, string>>, toPage = 1) => {
    const next = new URLSearchParams();
    for (const key of FILTERS) {
      const value = key in changes ? changes[key] : filters[key];
      if (value) next.set(key, value);
    }
    if (toPage > 1) next.set("page", String(toPage));
    const text = next.toString();
    return text ? `?${text}` : "";
  };
  const change = (key: Filter, value: string | undefined) =>
    void navigate(`/audit${query({ [key]: value })}`);

  const search = query({}, page);
  const audit = useQuery({
    queryKey: ["audit", search],
    queryFn: () =>
      apiRequest<{ data: AuditEntry[]; meta: { page: number; page_size: number; total: number } }>(
        `/api/v1/audit${search}`,
      ),
    placeholderData: keepPreviousData,
    enabled: !wrongOrder,
    staleTime: 0, // people look here for what has just happened
  });
  const names = useQuery({
    queryKey: ["audit-names"],
    queryFn: async () => {
      const [members, locations, categories] = await Promise.all([
        apiRequest<Member[]>("/api/v1/org/members"),
        apiRequest<LocationItem[]>("/api/v1/locations"),
        apiRequest<Category[]>("/api/v1/items/categories"),
      ]);
      return {
        people: members.map((m) => ({ id: m.user_id, name: m.name })),
        byId: new Map([
          ...members.flatMap((m) => [[m.user_id, m.name] as const, [m.id, m.name] as const]),
          ...locations.map((l) => [l.id, l.name] as const),
          ...categories.map((c) => [c.id, c.name] as const),
        ]),
      };
    },
  });
  const failed = [audit, names].find((q) => q.isError);
  const filtered = Object.keys(filters).length > 0;

  const dateInput = (key: "date_from" | "date_to", label: string) => (
    <label className="block min-w-0 text-xs font-medium text-slate-600">
      {label}
      <input
        // A new key when the filters are cleared: the browser keeps half a date in the field.
        key={filters[key] ?? ""}
        type="date"
        min="2000-01-01"
        max="2199-12-31"
        defaultValue={filters[key] ?? ""}
        onBlur={(e) => {
          if (e.target.value !== (filters[key] ?? "")) change(key, e.target.value || undefined);
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter") e.currentTarget.blur();
        }}
        aria-invalid={wrongOrder || undefined}
        aria-describedby={wrongOrder ? `${id}-order` : undefined}
        className={clsx(
          "mt-1 block w-full rounded-lg border bg-white px-2.5 py-2 text-sm font-normal text-slate-900 focus:border-brand-600",
          wrongOrder ? "border-status-expired" : "border-slate-300",
        )}
      />
    </label>
  );

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-6xl">
      <p className="text-sm font-medium text-slate-500">Security</p>
      <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
        Audit log
      </h1>
      <p className="mt-1 text-slate-600">
        Who did what, and when. Entries can&apos;t be changed or deleted.
      </p>

      <div className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="space-y-3 border-b border-slate-100 p-4 sm:px-5">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <FilterSelect
              label="About"
              any="Everything"
              value={filters.area}
              options={AREAS}
              onChange={(v) => change("area", v)}
            />
            <FilterSelect
              label="Person"
              any="Anyone"
              value={filters.actor_user_id}
              options={names.data?.people}
              onChange={(v) => change("actor_user_id", v)}
            />
            {dateInput("date_from", "From")}
            {dateInput("date_to", "To")}
          </div>
          {wrongOrder && (
            <p id={`${id}-order`} role="alert" className="text-sm font-medium text-status-expired">
              The first date must not be after the last one.
            </p>
          )}
          {filtered && (
            <Link
              to="/audit"
              className="inline-block text-sm font-semibold text-brand-600 hover:text-brand-700"
            >
              Clear filters
            </Link>
          )}
        </div>

        {wrongOrder ? null : failed ? (
          <div className="p-5">
            <QueryError error={failed.error} onRetry={() => void failed.refetch()} />
          </div>
        ) : !audit.data || !names.data ? (
          <p aria-busy="true" className="p-5 text-slate-600">
            Loading audit log…
          </p>
        ) : audit.data.data.length === 0 ? (
          <p className="px-5 py-8 text-center text-slate-600">
            {page > 1 ? (
              <>
                This page is empty.{" "}
                <Link to={`/audit${query({})}`} className="font-semibold text-brand-600">
                  Go to the first page
                </Link>
              </>
            ) : filtered ? (
              "Nothing matches these filters."
            ) : (
              "Nothing has happened yet."
            )}
          </p>
        ) : (
          <div
            aria-busy={audit.isPlaceholderData}
            className={clsx("transition-opacity", audit.isPlaceholderData && "opacity-60")}
          >
            <ol aria-label="Audit entries" className="divide-y divide-slate-200">
              {audit.data.data.map((entry) => (
                <Entry key={entry.id} entry={entry} names={names.data.byId} />
              ))}
            </ol>
            <Pagination
              page={audit.data.meta.page}
              pageSize={audit.data.meta.page_size}
              total={audit.data.meta.total}
              href={(to) => `/audit${query({}, to)}`}
            />
          </div>
        )}
      </div>
    </section>
  );
}

function Entry({ entry, names }: { entry: AuditEntry; names: Map<string, string> }) {
  const { who, what } = describeEvent(entry);
  // Do not repeat the name that is in the sentence.
  const about = entry.entity_name !== who ? entry.entity_name : null;
  return (
    <li className="flex flex-wrap items-start justify-between gap-x-6 gap-y-1 px-5 py-4">
      <div className="min-w-0 flex-1 basis-72 break-words">
        <p>
          <span className="font-medium">{who}</span> {what}
        </p>
        {entry.item_id ? (
          <Link
            to={`/items/${entry.item_id}`}
            className="text-sm font-medium text-brand-600 hover:text-brand-700"
          >
            {entry.item_title}
          </Link>
        ) : (
          about && <p className="text-sm font-medium text-slate-800">{about}</p>
        )}
        {describeChanges(entry, names).map((line) => (
          <p key={line} className="text-sm text-slate-700">
            {line}
          </p>
        ))}
      </div>
      <p className="text-sm text-slate-500 sm:text-right">
        <time dateTime={entry.created_at}>
          {new Date(entry.created_at).toLocaleString(undefined, {
            dateStyle: "medium",
            timeStyle: "medium",
          })}
        </time>
        {entry.ip && <span className="block">IP address {entry.ip}</span>}
      </p>
    </li>
  );
}
