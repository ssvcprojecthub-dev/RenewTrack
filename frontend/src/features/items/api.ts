import { useQuery } from "@tanstack/react-query";

import { useAuth } from "@/features/auth/AuthProvider";
import { devDataset } from "@/features/auth/devSession";

import { fetchDashboardSummary } from "./fetchDashboard";
import { fetchItems } from "./fetchItems";
import type { ItemListQuery } from "./types";

function useDataset() {
  return devDataset(useAuth().token);
}

export function useItems(query: ItemListQuery) {
  const dataset = useDataset();
  return useQuery({
    queryKey: ["items", "list", dataset, query],
    queryFn: () => fetchItems(query, dataset),
  });
}

/** Per-location and organization status summary via GET /api/v1/dashboard/summary (US-16). */
export function useDashboardSummary(locationId?: string) {
  const dataset = useDataset();
  return useQuery({
    // Under "items" so every item change that invalidates ["items"] refreshes the dashboard too.
    queryKey: ["items", "summary", dataset, locationId ?? null],
    queryFn: () => fetchDashboardSummary(locationId, dataset),
  });
}
