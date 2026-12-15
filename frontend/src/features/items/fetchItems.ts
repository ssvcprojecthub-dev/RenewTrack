import { api } from "@/api/client";
import { toApiRequestError } from "@/api/errors";
import type { DevDataset } from "@/features/auth/devSession";

import { listFixtureItems } from "./fixtures";
import type { ItemListQuery, ItemPage } from "./types";

/** GET /api/v1/items. In a dev fixture session, served from typed fixtures instead. */
export async function fetchItems(
  query: ItemListQuery,
  dataset: DevDataset | null,
): Promise<ItemPage> {
  if (dataset) return listFixtureItems(dataset, query);
  const { data, error, response } = await api.GET("/api/v1/items", { params: { query } });
  if (error !== undefined || !data) throw toApiRequestError(error, response);
  return data;
}
