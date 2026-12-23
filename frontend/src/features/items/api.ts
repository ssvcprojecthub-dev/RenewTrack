import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useAuth } from "@/features/auth/AuthProvider";
import { devDataset } from "@/features/auth/devSession";

import { fetchDashboardSummary, type SummaryQuery } from "./fetchDashboard";
import {
  acknowledgeItem,
  fetchFilterOptions,
  fetchHistory,
  fetchItem,
  fetchItems,
  fetchNames,
  renewItem,
  setArchived,
} from "./fetchItems";
import type { ItemDetail, ItemListQuery, RenewBody } from "./types";

export function useDataset() {
  return devDataset(useAuth().token);
}

export function useItems(
  query: ItemListQuery,
  /** keepPrevious: while loading, go on showing the items of the query before. */
  { enabled = true, keepPrevious = false } = {},
) {
  const dataset = useDataset();
  return useQuery({
    queryKey: ["items", "list", dataset, query],
    queryFn: () => fetchItems(query, dataset),
    enabled,
    placeholderData: keepPrevious ? keepPreviousData : undefined,
  });
}

/** What the item list can be filtered by. */
export function useFilterOptions() {
  const dataset = useDataset();
  return useQuery({
    queryKey: ["items", "filter-options", dataset],
    queryFn: () => fetchFilterOptions(dataset),
  });
}

/** Per-location and organization status summary via GET /api/v1/dashboard/summary (US-16). */
export function useDashboardSummary(query: SummaryQuery = {}) {
  const dataset = useDataset();
  return useQuery({
    // Under "items" so every item change that invalidates ["items"] refreshes the dashboard too.
    queryKey: ["items", "summary", dataset, query],
    queryFn: () => fetchDashboardSummary(query, dataset),
  });
}

export function useItem(id: string) {
  const dataset = useDataset();
  return useQuery({
    queryKey: ["items", "detail", dataset, id],
    queryFn: () => fetchItem(id, dataset),
  });
}

/** Past and current cycles, newest first (US-09). */
export function useItemHistory(id: string) {
  const dataset = useDataset();
  return useQuery({
    queryKey: ["items", "history", dataset, id],
    queryFn: () => fetchHistory(id, dataset),
  });
}

/** Display names for the IDs on an item. */
export function useItemNames(item: ItemDetail) {
  const dataset = useDataset();
  return useQuery({
    queryKey: [
      "items",
      "names",
      dataset,
      item.location_id,
      item.category_id,
      item.responsible_user_id,
    ],
    queryFn: () => fetchNames(item, dataset),
  });
}

/** Refetch everything about items, including the edit form's own ["item", id] query. */
function useRefreshItems(id: string) {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["items"] }),
      client.invalidateQueries({ queryKey: ["item", id] }),
      client.invalidateQueries({ queryKey: ["calendar"] }),
      client.invalidateQueries({ queryKey: ["notifications"] }), // its reminders are now read
    ]);
}

export function useRenewItem(id: string) {
  const dataset = useDataset();
  const refresh = useRefreshItems(id);
  return useMutation({
    mutationFn: (body: RenewBody) => renewItem(id, body, dataset),
    onSuccess: refresh,
  });
}

export function useAcknowledge(id: string) {
  const dataset = useDataset();
  const refresh = useRefreshItems(id);
  return useMutation({
    mutationFn: () => acknowledgeItem(id, dataset),
    onSuccess: refresh,
  });
}

export function useSetArchived(id: string) {
  const dataset = useDataset();
  const refresh = useRefreshItems(id);
  return useMutation({
    mutationFn: (archived: boolean) => setArchived(id, archived, dataset),
    onSuccess: refresh,
  });
}
