import { useQueries, useQuery } from "@tanstack/react-query";

import { useAuth } from "@/features/auth/AuthProvider";
import { devDataset } from "@/features/auth/devSession";

import { fetchItems } from "./fetchItems";
import type { ItemListQuery, ItemPage, ItemStatus } from "./types";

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

/**
 * Item count per status, read from meta.total of GET /items?status=…&page_size=1.
 * TODO(US-16, RT-252): switch to GET /dashboard/summary once it has a response schema.
 */
export function useStatusCounts(statuses: readonly ItemStatus[], locationId?: string) {
  const dataset = useDataset();
  return useQueries({
    queries: statuses.map((status) => {
      const query: ItemListQuery = { status, page_size: 1, location_id: locationId };
      return {
        queryKey: ["items", "count", dataset, query],
        queryFn: () => fetchItems(query, dataset),
        select: (page: ItemPage) => page.meta.total,
      };
    }),
  });
}
