import { Link, useSearchParams } from "react-router-dom";

import { QueryError } from "@/components/QueryError";
import { STATUS_META, StatusBadge } from "@/components/StatusBadge";
import { describeDaysLeft, formatDate } from "@/lib/dates";

import { useItems } from "./api";
import { itemsListHref, parseItemFilters } from "./filters";

// US-17, US-19. Reads its filters from the URL so dashboard cards can link here (RT-255).
// TODO(US-17): full table with filter controls, sorting, paging and export (US-19).
export function ItemsListPage() {
  const [params] = useSearchParams();
  const filters = parseItemFilters(params);
  const query = { ...filters, page_size: 100 };
  const items = useItems(query);
  const filtered = Boolean(filters.status || filters.location_id || filters.q);

  return (
    <section aria-labelledby="page-title" className="max-w-6xl">
      <h1 id="page-title" className="text-2xl font-semibold">
        Compliance items
      </h1>

      {filtered && (
        <p className="mt-3 flex flex-wrap items-center gap-2 text-sm">
          <span>Filtered by:</span>
          {filters.status && (
            <span className="font-medium">{STATUS_META[filters.status].label}</span>
          )}
          {filters.q && <span className="font-medium">“{filters.q}”</span>}
          {filters.location_id && <span className="font-medium">one location</span>}
          <Link to={itemsListHref()} className="underline">
            Clear filters
          </Link>
        </p>
      )}

      <div className="mt-4">
        {items.isPending ? (
          <p aria-busy="true" className="text-gray-600">
            Loading items…
          </p>
        ) : items.isError ? (
          <QueryError error={items.error} onRetry={() => void items.refetch()} />
        ) : items.data.data.length === 0 ? (
          <p className="rounded border bg-white p-4 text-gray-700">
            {filtered ? "No items match these filters." : "No items yet."}
          </p>
        ) : (
          <>
            <p className="mb-2 text-sm text-gray-700">
              {items.data.meta.total} {items.data.meta.total === 1 ? "item" : "items"}
            </p>
            <ul className="divide-y rounded border bg-white">
              {items.data.data.map((item) => (
                <li key={item.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center">
                  <div className="min-w-0 flex-1">
                    <Link
                      to={`/items/${item.id}`}
                      className="font-medium text-blue-800 underline-offset-2 hover:underline"
                    >
                      {item.title}
                    </Link>
                    <p className="mt-0.5 text-sm text-gray-700">
                      {describeDaysLeft(item.days_until_expiry)} ·{" "}
                      <time dateTime={item.expiry_date}>{formatDate(item.expiry_date)}</time>
                    </p>
                  </div>
                  <StatusBadge status={item.status} />
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </section>
  );
}
