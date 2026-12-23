import type { ItemListQuery, ItemStatus } from "./types";

/** The item-list filters that live in the URL, so dashboard cards can link to a filtered list. */
export type ItemFilters = Pick<
  ItemListQuery,
  "status" | "location_id" | "responsible_user_id" | "q" | "expiry_to" | "include_archived"
>;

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
  const responsible = params.get("responsible_user_id");
  if (responsible) filters.responsible_user_id = responsible;
  const q = params.get("q")?.trim();
  if (q) filters.q = q;
  const expiryTo = params.get("expiry_to");
  if (expiryTo && /^\d{4}-\d{2}-\d{2}$/.test(expiryTo)) filters.expiry_to = expiryTo;
  if (params.get("include_archived") === "true") filters.include_archived = true;
  return filters;
}

/** Build the /items URL for a set of filters. */
export function itemsListHref(filters: ItemFilters = {}): string {
  const params = new URLSearchParams();
  if (filters.status) params.set("status", filters.status);
  if (filters.location_id) params.set("location_id", filters.location_id);
  if (filters.responsible_user_id) {
    params.set("responsible_user_id", filters.responsible_user_id);
  }
  if (filters.q) params.set("q", filters.q);
  if (filters.expiry_to) params.set("expiry_to", filters.expiry_to);
  if (filters.include_archived) params.set("include_archived", "true");
  const qs = params.toString();
  return qs ? `/items?${qs}` : "/items";
}
