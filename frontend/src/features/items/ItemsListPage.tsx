import clsx from "clsx";
import { useId, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { apiDownload } from "@/api/workspace";
import { CloseIcon, PlusIcon, SearchIcon } from "@/components/icons";
import { Pagination } from "@/components/Pagination";
import { QueryError } from "@/components/QueryError";
import { STATUS_META } from "@/components/StatusBadge";
import { useAuth } from "@/features/auth/AuthProvider";
import { can } from "@/features/auth/permissions";
import { useMe } from "@/features/auth/useMe";
import { formatDate } from "@/lib/dates";

import { useDataset, useFilterOptions, useItems } from "./api";
import type { Option } from "./fetchItems";
import {
  itemsListHref,
  itemsQueryString,
  parseItemFilters,
  SORTS,
  STATUSES,
  type ItemFilters,
} from "./filters";
import { ItemRows } from "./ItemRows";

const PAGE_SIZE = 25;

// US-17, US-19. Reads its filters from the URL so dashboard cards can link here (RT-255).
export function ItemsListPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { role } = useAuth();
  const me = useMe().data;
  const searchId = useId();
  const filters = parseItemFilters(params);
  const items = useItems({ ...filters, page_size: PAGE_SIZE }, { keepPrevious: true });
  const options = useFilterOptions().data;
  const dataset = useDataset();
  const [exportError, setExportError] = useState<string | null>(null);
  // "Show archived" adds items, so it is not a filter that could hide something.
  const { include_archived: showArchived = false, sort } = filters;
  const filtered =
    itemsQueryString({
      ...filters,
      include_archived: undefined,
      sort: undefined,
      page: undefined,
    }) !== "";

  // Other filters give another list, so start at its first page.
  const change = (changes: ItemFilters) =>
    navigate(itemsListHref({ ...filters, page: undefined, ...changes }));
  const without = (key: keyof ItemFilters) =>
    itemsListHref({ ...filters, page: undefined, [key]: undefined });
  const nameOf = (list: Option[] | undefined, id: string | null | undefined) =>
    list?.find((o) => o.id === id)?.name;

  function onExport() {
    setExportError(null);
    const query = itemsQueryString({ ...filters, page: undefined });
    apiDownload(`/api/v1/items/export${query}`, "renewtrack-items.csv").catch((err: unknown) =>
      setExportError(err instanceof Error ? err.message : "The export failed. Try again."),
    );
  }

  function onSearch(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const q = String(new FormData(e.currentTarget).get("q") ?? "").trim();
    change({ q: q || undefined });
  }

  const title = filters.status ? STATUS_META[filters.status].label : "All items";
  // Not the number that belonged to the filters before.
  const total = items.isPlaceholderData ? undefined : items.data?.meta.total;

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-7xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-slate-500">Items</p>
          <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
            {title}
            {total !== undefined && <span className="text-slate-500"> ({total})</span>}
          </h1>
          <p className="mt-1 text-slate-600">Your licences, permits, policies and contracts.</p>
        </div>
        <div className="flex items-center gap-2">
          {dataset === null && can(role, "data.import_export") && (
            <button
              type="button"
              onClick={onExport}
              disabled={!total}
              title="Download the items in this list as a spreadsheet (CSV)"
              className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 font-semibold text-slate-700 shadow-sm hover:bg-slate-50 disabled:opacity-60"
            >
              Export
            </button>
          )}
          {can(role, "items.write") && (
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
      {exportError && (
        <p role="alert" className="mt-3 text-sm font-medium text-status-expired">
          {exportError}
        </p>
      )}

      <div className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="space-y-3 p-4 sm:px-5">
          <form role="search" onSubmit={onSearch} className="relative max-w-md">
            <label htmlFor={searchId} className="sr-only">
              Search items
            </label>
            <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              key={filters.q ?? ""}
              id={searchId}
              name="q"
              type="search"
              defaultValue={filters.q ?? ""}
              maxLength={100}
              placeholder="Search by title, reference or authority"
              className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm placeholder:text-slate-500 focus:border-brand-600"
            />
          </form>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
            <Select
              label="Status"
              value={filters.status}
              any="Any status"
              options={STATUSES.map((s) => ({ id: s, name: STATUS_META[s].label }))}
              onChange={(v) => change({ status: STATUSES.find((s) => s === v) })}
            />
            <Select
              label="Location"
              value={filters.location_id}
              any="All locations"
              options={options?.locations}
              onChange={(v) => change({ location_id: v })}
            />
            <Select
              label="Category"
              value={filters.category_id}
              any="All categories"
              options={options?.categories}
              onChange={(v) => change({ category_id: v })}
            />
            <Select
              label="Responsible person"
              value={filters.responsible_user_id}
              any="Anyone"
              options={options?.people}
              onChange={(v) => change({ responsible_user_id: v })}
            />
            <Select
              label="Sort by"
              value={sort ?? SORTS[0]!.value}
              options={SORTS.map((s) => ({ id: s.value, name: s.label }))}
              onChange={(v) => change({ sort: SORTS.find((s) => s.value === v)?.value })}
            />
          </div>
          {!filters.status && (
            <label className="inline-flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={showArchived}
                onChange={(e) => change({ include_archived: e.target.checked || undefined })}
                className="h-4 w-4 rounded border-slate-300"
              />
              Show archived items
            </label>
          )}

          {filtered && (
            <ul aria-label="Active filters" className="flex flex-wrap items-center gap-2 text-sm">
              {filters.status && (
                <FilterChip
                  label={`Status: ${STATUS_META[filters.status].label}`}
                  href={without("status")}
                  tone={`${STATUS_META[filters.status].soft} ${STATUS_META[filters.status].text} ${STATUS_META[filters.status].border}`}
                />
              )}
              {filters.expiry_to && (
                <FilterChip
                  label={`Expiring by ${formatDate(filters.expiry_to)}`}
                  href={without("expiry_to")}
                />
              )}
              {filters.q && <FilterChip label={`Search: “${filters.q}”`} href={without("q")} />}
              {filters.responsible_user_id && (
                <FilterChip
                  label={
                    filters.responsible_user_id === me?.user_id
                      ? "Assigned to you"
                      : `Responsible: ${nameOf(options?.people, filters.responsible_user_id) ?? "one person"}`
                  }
                  href={without("responsible_user_id")}
                />
              )}
              {filters.location_id && (
                <FilterChip
                  label={`Location: ${nameOf(options?.locations, filters.location_id) ?? "one location"}`}
                  href={without("location_id")}
                />
              )}
              {filters.category_id && (
                <FilterChip
                  label={`Category: ${nameOf(options?.categories, filters.category_id) ?? "one category"}`}
                  href={without("category_id")}
                />
              )}
              <li>
                <Link
                  to={itemsListHref({ include_archived: filters.include_archived, sort })}
                  className="font-semibold text-brand-600 hover:text-brand-700"
                >
                  Clear filters
                </Link>
              </li>
            </ul>
          )}
        </div>

        {items.isPending ? (
          <p aria-busy="true" className="px-5 py-6 text-slate-600">
            Loading items…
          </p>
        ) : items.isError ? (
          <div className="p-5">
            <QueryError error={items.error} onRetry={() => void items.refetch()} />
          </div>
        ) : items.data.meta.total === 0 ? (
          <p className="px-5 py-8 text-center text-slate-600">
            {filtered ? "No items match these filters." : "No items yet."}
          </p>
        ) : (
          <div
            aria-busy={items.isPlaceholderData}
            className={clsx("transition-opacity", items.isPlaceholderData && "opacity-60")}
          >
            {items.data.data.length === 0 ? (
              <p className="px-5 py-8 text-center text-slate-600">
                This page is empty: the list is shorter now.{" "}
                <Link
                  to={itemsListHref({ ...filters, page: undefined })}
                  className="font-semibold text-brand-600 hover:text-brand-700"
                >
                  Go to the first page
                </Link>
              </p>
            ) : (
              <>
                <ItemRows items={items.data.data} />
                <Pagination
                  page={items.data.meta.page}
                  pageSize={items.data.meta.page_size}
                  total={items.data.meta.total}
                  href={(page) => itemsListHref({ ...filters, page })}
                />
              </>
            )}
          </div>
        )}
      </div>
    </section>
  );
}

function Select({
  label,
  value,
  any,
  options = [],
  onChange,
}: {
  label: string;
  value: string | null | undefined;
  /** The choice that means no filter. */
  any?: string;
  options?: readonly Option[];
  onChange: (value: string | undefined) => void;
}) {
  return (
    <label className="block min-w-0 text-xs font-medium text-slate-600">
      {label}
      <select
        value={options.find((o) => o.id === value)?.id ?? ""}
        onChange={(e) => onChange(e.target.value || undefined)}
        className="mt-1 block w-full truncate rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm font-normal text-slate-900 focus:border-brand-600"
      >
        {any && <option value="">{any}</option>}
        {options.map((o) => (
          <option key={o.id} value={o.id}>
            {o.name}
          </option>
        ))}
      </select>
    </label>
  );
}

function FilterChip({
  label,
  href,
  tone = "bg-slate-50 text-slate-700 border-slate-200",
}: {
  label: string;
  href: string;
  tone?: string;
}) {
  return (
    <li>
      <span
        className={`inline-flex items-center gap-1 rounded-md border py-1 pl-2.5 pr-1 font-medium ${tone}`}
      >
        {label}
        <Link
          to={href}
          className="rounded p-0.5 hover:bg-black/5"
          aria-label={`Remove filter ${label}`}
        >
          <CloseIcon className="h-3.5 w-3.5" />
        </Link>
      </span>
    </li>
  );
}
