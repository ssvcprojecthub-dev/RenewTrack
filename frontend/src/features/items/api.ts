import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";

import { useAuth } from "@/features/auth/AuthProvider";
import { devDataset } from "@/features/auth/devSession";

import { fetchItem, fetchItems, renewItem } from "./fetchItems";
import type { ItemListQuery, ItemPage, ItemStatus, RenewBody } from "./types";

export function useDataset() {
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

export function useItem(id: string) {
  const dataset = useDataset();
  return useQuery({
    queryKey: ["items", "detail", dataset, id],
    queryFn: () => fetchItem(id, dataset),
  });
}

/** Renew an item; on success every items query (lists, counts, detail) refetches. */
export function useRenewItem(id: string) {
  const dataset = useDataset();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: RenewBody) => renewItem(id, body, dataset),
    onSuccess: (item) => {
      client.setQueryData(["items", "detail", dataset, id], item);
      return client.invalidateQueries({ queryKey: ["items"] });
    },
  });
}
