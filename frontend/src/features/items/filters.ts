import type { ItemListQuery, ItemStatus } from "./types";

/** The item-list filters that live in the URL, so dashboard cards can link to a filtered list. */
export type ItemFilters = Pick<ItemListQuery, "status" | "location_id" | "q">;

const STATUSES: readonly ItemStatus[] = [
  "expired",
  "expiring_7",
  "expiring_30",
  "expiring_90",
  "healthy",
  "archived",
];

function isStatus(value: string | null): value is ItemStatus {
  return value !== null && (STATUSES as readonly string[]).includes(value);
}

/** Read filters from a query string, ignoring unknown or invalid values. */
export function parseItemFilters(params: URLSearchParams): ItemFilters {
  const filters: ItemFilters = {};
  const status = params.get("status");
  if (isStatus(status)) filters.status = status;
  const locationId = params.get("location_id");
  if (locationId) filters.location_id = locationId;
  const q = params.get("q")?.trim();
  if (q) filters.q = q;
  return filters;
}

/** Build the /items URL for a set of filters. */
export function itemsListHref(filters: ItemFilters = {}): string {
  const params = new URLSearchParams();
  if (filters.status) params.set("status", filters.status);
  if (filters.location_id) params.set("location_id", filters.location_id);
  if (filters.q) params.set("q", filters.q);
  const qs = params.toString();
  return qs ? `/items?${qs}` : "/items";
}
