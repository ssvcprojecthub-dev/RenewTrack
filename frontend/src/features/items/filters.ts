import type { ItemListQuery, ItemSort, ItemStatus } from "./types";

/** What the item list shows. It lives in the URL, so other pages can link to a filtered list. */
export type ItemFilters = Pick<
  ItemListQuery,
  | "status"
  | "location_id"
  | "category_id"
  | "responsible_user_id"
  | "q"
  | "expiry_to"
  | "include_archived"
  | "sort"
  | "page"
>;

/** The first one is used when the URL names none. */
export const SORTS: readonly { value: ItemSort; label: string }[] = [
  { value: "expiry_date", label: "Expiring soonest" },
  { value: "-expiry_date", label: "Expiring latest" },
  { value: "title", label: "Title A–Z" },
  { value: "-title", label: "Title Z–A" },
];

export const STATUSES: readonly ItemStatus[] = [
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
  const categoryId = params.get("category_id");
  if (categoryId) filters.category_id = categoryId;
  const responsible = params.get("responsible_user_id");
  if (responsible) filters.responsible_user_id = responsible;
  const q = params.get("q")?.trim();
  if (q) filters.q = q;
  const expiryTo = params.get("expiry_to");
  if (expiryTo && /^\d{4}-\d{2}-\d{2}$/.test(expiryTo)) filters.expiry_to = expiryTo;
  if (params.get("include_archived") === "true") filters.include_archived = true;
  const sort = SORTS.slice(1).find((s) => s.value === params.get("sort"));
  if (sort) filters.sort = sort.value;
  const page = params.get("page");
  if (page && /^[1-9]\d{0,5}$/.test(page) && page !== "1") filters.page = Number(page);
  return filters;
}

/** The filters as a query string: "" or "?status=expired". */
export function itemsQueryString(filters: ItemFilters): string {
  const params = new URLSearchParams();
  if (filters.status) params.set("status", filters.status);
  if (filters.location_id) params.set("location_id", filters.location_id);
  if (filters.category_id) params.set("category_id", filters.category_id);
  if (filters.responsible_user_id) {
    params.set("responsible_user_id", filters.responsible_user_id);
  }
  if (filters.q) params.set("q", filters.q);
  if (filters.expiry_to) params.set("expiry_to", filters.expiry_to);
  if (filters.include_archived) params.set("include_archived", "true");
  if (filters.sort && filters.sort !== SORTS[0]!.value) params.set("sort", filters.sort);
  if (filters.page && filters.page > 1) params.set("page", String(filters.page));
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

/** Build the /items URL for a set of filters. */
export function itemsListHref(filters: ItemFilters = {}): string {
  return `/items${itemsQueryString(filters)}`;
}
