import { api } from "@/api/client";
import { toApiRequestError } from "@/api/errors";
import type { DevDataset } from "@/features/auth/devSession";

import { getFixtureItem, listFixtureItems, renewFixtureItem } from "./fixtures";
import type { Item, ItemListQuery, ItemPage, RenewBody } from "./types";

// Each call goes to the API, or to typed fixtures in a dev fixture session (devSession.ts).

/** GET /api/v1/items */
export async function fetchItems(
  query: ItemListQuery,
  dataset: DevDataset | null,
): Promise<ItemPage> {
  if (dataset) return listFixtureItems(dataset, query);
  const { data, error, response } = await api.GET("/api/v1/items", { params: { query } });
  if (error !== undefined || !data) throw toApiRequestError(error, response);
  return data;
}

/** GET /api/v1/items/{item_id} */
export async function fetchItem(id: string, dataset: DevDataset | null): Promise<Item> {
  if (dataset) return getFixtureItem(dataset, id);
  const { data, error, response } = await api.GET("/api/v1/items/{item_id}", {
    params: { path: { item_id: id } },
  });
  if (error !== undefined || !data) throw toApiRequestError(error, response);
  return data;
}

/** POST /api/v1/items/{item_id}/renew */
export async function renewItem(
  id: string,
  body: RenewBody,
  dataset: DevDataset | null,
): Promise<Item> {
  if (dataset) return renewFixtureItem(dataset, id, body);
  const { data, error, response } = await api.POST("/api/v1/items/{item_id}/renew", {
    params: { path: { item_id: id } },
    body,
  });
  if (error !== undefined || !data) throw toApiRequestError(error, response);
  return data;
}
