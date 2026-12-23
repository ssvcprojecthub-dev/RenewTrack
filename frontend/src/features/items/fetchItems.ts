import { api } from "@/api/client";
import { apiRequest, type Category, type LocationItem, type Member } from "@/api/workspace";
import { toApiRequestError } from "@/api/errors";
import type { DevDataset } from "@/features/auth/devSession";

import {
  acknowledgeFixtureItem,
  archiveFixtureItem,
  FIXTURE_NAMES,
  fixtureFilterOptions,
  getFixtureHistory,
  getFixtureItem,
  listFixtureItems,
  renewFixtureItem,
} from "./fixtures";
import type { Item, ItemCycle, ItemDetail, ItemListQuery, ItemPage, RenewBody } from "./types";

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
export async function fetchItem(id: string, dataset: DevDataset | null): Promise<ItemDetail> {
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

/** GET /api/v1/items/{item_id}/history, newest first. */
export async function fetchHistory(id: string, dataset: DevDataset | null): Promise<ItemCycle[]> {
  if (dataset) return getFixtureHistory(dataset, id);
  const { data, error, response } = await api.GET("/api/v1/items/{item_id}/history", {
    params: { path: { item_id: id } },
  });
  if (error !== undefined || !data) throw toApiRequestError(error, response);
  return data;
}

/** POST /api/v1/items/{item_id}/archive or /unarchive */
export async function setArchived(
  id: string,
  archived: boolean,
  dataset: DevDataset | null,
): Promise<void> {
  if (dataset) return archiveFixtureItem(dataset, id, archived);
  const { error, response } = await api.POST(
    archived ? "/api/v1/items/{item_id}/archive" : "/api/v1/items/{item_id}/unarchive",
    { params: { path: { item_id: id } } },
  );
  if (error !== undefined) throw toApiRequestError(error, response);
}

/** POST /api/v1/items/{item_id}/acknowledge: "I'm working on it" (US-23). */
export async function acknowledgeItem(id: string, dataset: DevDataset | null): Promise<void> {
  if (dataset) return acknowledgeFixtureItem(dataset, id);
  const { error, response } = await api.POST("/api/v1/items/{item_id}/acknowledge", {
    params: { path: { item_id: id } },
  });
  if (error !== undefined) throw toApiRequestError(error, response);
}

export type Option = { id: string; name: string };
export type FilterOptions = { locations: Option[]; categories: Option[]; people: Option[] };

/** The locations, categories and people that items can be filtered by. */
export async function fetchFilterOptions(dataset: DevDataset | null): Promise<FilterOptions> {
  if (dataset) return fixtureFilterOptions();
  const [locations, categories, members] = await Promise.all([
    apiRequest<LocationItem[]>("/api/v1/locations"),
    apiRequest<Category[]>("/api/v1/items/categories"),
    apiRequest<Member[]>("/api/v1/org/members"),
  ]);
  const people = members.map((m) => ({
    id: m.user_id,
    name: m.status === "active" ? m.name : `${m.name} (deactivated)`,
  }));
  return { locations, categories, people: people.sort((a, b) => a.name.localeCompare(b.name)) };
}

export type ItemNames = { location?: string; category?: string; responsible?: string };

/** Names for an item's location, category and responsible person. */
export async function fetchNames(item: ItemDetail, dataset: DevDataset | null): Promise<ItemNames> {
  if (dataset) {
    return {
      category: FIXTURE_NAMES.category,
      location: FIXTURE_NAMES.locations[item.location_id],
      responsible: FIXTURE_NAMES.people[item.responsible_user_id],
    };
  }
  const [locations, categories, members] = await Promise.all([
    apiRequest<LocationItem[]>("/api/v1/locations"),
    apiRequest<Category[]>("/api/v1/items/categories"),
    apiRequest<Member[]>("/api/v1/org/members"),
  ]);
  return {
    location: locations.find((l) => l.id === item.location_id)?.name,
    category: categories.find((c) => c.id === item.category_id)?.name,
    responsible: members.find((m) => m.user_id === item.responsible_user_id)?.name,
  };
}
