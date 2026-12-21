import { useQuery } from "@tanstack/react-query";

import { api, getAccessToken } from "@/api/client";
import { ApiRequestError, toApiRequestError } from "@/api/errors";
import type { components } from "@/api/schema";
import type { DevDataset } from "@/features/auth/devSession";
import { useDataset } from "@/features/items/api";

import { listFixtureDocuments } from "./fixtures";

export type ItemDocument = components["schemas"]["DocumentOut"];

export const documentsKey = (dataset: DevDataset | null, itemId: string) =>
  ["items", "documents", dataset, itemId] as const;

/** GET /api/v1/items/{item_id}/documents */
export async function fetchDocuments(
  itemId: string,
  dataset: DevDataset | null,
): Promise<ItemDocument[]> {
  if (dataset) return listFixtureDocuments(itemId);
  const { data, error, response } = await api.GET("/api/v1/items/{item_id}/documents", {
    params: { path: { item_id: itemId } },
  });
  if (error !== undefined || !data) throw toApiRequestError(error, response);
  return data;
}

export function useDocuments(itemId: string) {
  const dataset = useDataset();
  return useQuery({
    queryKey: documentsKey(dataset, itemId),
    queryFn: () => fetchDocuments(itemId, dataset),
  });
}

/**
 * Save a document to the user's device. The API answers with a redirect to a short-lived storage
 * link. A plain link cannot be used, because the API needs the Authorization header; browsers
 * drop that header when the redirect leaves the API's origin.
 */
export async function downloadDocument(
  doc: ItemDocument,
  dataset: DevDataset | null,
): Promise<void> {
  if (dataset) {
    throw new ApiRequestError("Sample documents cannot be downloaded.", 400, "DEV_FIXTURE");
  }
  const response = await fetch(`/api/v1/documents/${doc.id}`, {
    headers: { Authorization: `Bearer ${getAccessToken() ?? ""}` },
  });
  if (!response.ok) {
    throw toApiRequestError(await response.json().catch(() => null), response);
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = doc.original_name;
  link.click();
  URL.revokeObjectURL(url);
}
