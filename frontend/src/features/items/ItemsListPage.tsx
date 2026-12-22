import { useQuery } from "@tanstack/react-query";
import { useId, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { apiDownload, apiRequest, type LocationItem } from "@/api/workspace";
import { CloseIcon, PlusIcon, SearchIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { STATUS_META } from "@/components/StatusBadge";
import { useAuth } from "@/features/auth/AuthProvider";
import { devDataset } from "@/features/auth/devSession";
import { can } from "@/features/auth/permissions";
import { formatDate } from "@/lib/dates";

import { useItems } from "./api";
import { itemsListHref, parseItemFilters, type ItemFilters } from "./filters";
import { ItemRows } from "./ItemRows";

// US-17, US-19. Reads its filters from the URL so dashboard cards can link here (RT-255).
export function ItemsListPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { role, token } = useAuth();
  const searchId = useId();
  const locFilterId = useId();
  const filters = parseItemFilters(params);
  const items = useItems({ ...filters, page_size: 100 });
  const isDevFixtures = Boolean(devDataset(token));
  const locations = useQuery({
    queryKey: ["locations"],
    queryFn: () => apiRequest<LocationItem[]>("/api/v1/locations"),
    enabled: !isDevFixtures,
    retry: false,
  });
  const filtered = Object.keys(filters).length > 0;

  const without = (key: keyof ItemFilters) => {
    const next = { ...filters };
    delete next[key];
    return itemsListHref(next);
  };

  function onSearch(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const q = String(new FormData(e.currentTarget).get("q") ?? "").trim();
    navigate(itemsListHref({ ...filters, q: q || undefined }));
  }

  const title = filters.status ? STATUS_META[filters.status].label : "All items";
  const total = items.data?.meta.total;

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
          {!isDevFixtures && can(role, "data.import_export") && (
            <button
              type="button"
              onClick={() => void apiDownload("/api/v1/items/export", "renewtrack-items.csv")}
              className="hidden rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 md:inline-flex"
            >
              Export CSV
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

      <div className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="space-y-3 p-4 sm:px-5">
          <div className="flex flex-wrap items-center gap-3">
            <form role="search" onSubmit={onSearch} className="relative max-w-md flex-1">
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
                placeholder="Search items…"
                className="w-full rounded-lg border border-slate-300 py-2 pl-9 pr-3 text-sm placeholder:text-slate-500 focus:border-brand-600"
              />
            </form>
            {(locations.data?.length ?? 0) > 0 && (
              <div>
                <label htmlFor={locFilterId} className="sr-only">
                  Filter by location
                </label>
                <select
                  id={locFilterId}
                  value={filters.location_id ?? ""}
                  onChange={(e) =>
                    navigate(
                      itemsListHref({
                        ...filters,
                        location_id: e.target.value || undefined,
                      }),
                    )
                  }
                  className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 focus:border-brand-600"
                >
                  <option value="">All locations</option>
                  {(locations.data ?? []).map((loc) => (
                    <option key={loc.id} value={loc.id}>
                      {loc.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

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
              {filters.location_id && (
                <FilterChip label="One location" href={without("location_id")} />
              )}
              <li>
                <Link
                  to={itemsListHref()}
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
        ) : items.data.data.length === 0 ? (
          <p className="px-5 py-8 text-center text-slate-600">
            {filtered ? "No items match these filters." : "No items yet."}
          </p>
        ) : (
          <ItemRows items={items.data.data} />
        )}
      </div>
    </section>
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
