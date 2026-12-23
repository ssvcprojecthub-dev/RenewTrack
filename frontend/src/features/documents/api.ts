import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/api/client";
import { ApiRequestError, toApiRequestError } from "@/api/errors";
import type { components } from "@/api/schema";
import type { DevDataset } from "@/features/auth/devSession";
import { useDataset } from "@/features/items/api";

import { deleteFixtureDocument, listFixtureDocuments } from "./fixtures";

export type ItemDocument = components["schemas"]["DocumentOut"];

const documentsKey = (dataset: DevDataset | null, itemId: string) =>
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

/** DELETE /api/v1/documents/{document_id} (US-15) */
async function deleteDocument(doc: ItemDocument, dataset: DevDataset | null): Promise<void> {
  if (dataset) return deleteFixtureDocument(doc);
  const { error, response } = await api.DELETE("/api/v1/documents/{document_id}", {
    params: { path: { document_id: doc.id } },
  });
  // Not found: someone else deleted it a moment ago, which is what was asked for.
  if (error !== undefined && response.status !== 404) throw toApiRequestError(error, response);
}

/** Reload an item's documents, and its activity, which mentions them. */
export function useRefreshDocuments(itemId: string) {
  const dataset = useDataset();
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: documentsKey(dataset, itemId) }),
      client.invalidateQueries({ queryKey: ["items", "activity", itemId] }),
    ]);
}

export function useDeleteDocument(itemId: string) {
  const dataset = useDataset();
  const refresh = useRefreshDocuments(itemId);
  return useMutation({
    mutationFn: (doc: ItemDocument) => deleteDocument(doc, dataset),
    onSuccess: refresh,
  });
}

/** GET /api/v1/documents/{document_id}/link: works without signing in, for about a minute. */
async function fetchLink(
  doc: ItemDocument,
  dataset: DevDataset | null,
  inline: boolean,
): Promise<string> {
  if (dataset) {
    throw new ApiRequestError("Sample documents cannot be opened.", 400, "DEV_FIXTURE");
  }
  const { data, error, response } = await api.GET("/api/v1/documents/{document_id}/link", {
    params: { path: { document_id: doc.id }, query: { inline } },
  });
  if (error !== undefined || !data) throw toApiRequestError(error, response);
  return data.url;
}

/** Save a document to the user's device. */
export async function downloadDocument(
  doc: ItemDocument,
  dataset: DevDataset | null,
): Promise<void> {
  const response = await fetch(await fetchLink(doc, dataset, false));
  if (!response.ok) {
    throw new ApiRequestError("The file could not be downloaded.", response.status, "STORAGE");
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = doc.original_name;
  link.click();
  URL.revokeObjectURL(url);
}

/**
 * Show a document in a new tab. The tab goes to the storage's own address, so that nothing in
 * the file can act as this site. It opens before the link is known, because browsers block
 * tabs that do not open right at the click.
 */
export async function viewDocument(doc: ItemDocument, dataset: DevDataset | null): Promise<void> {
  const tab = window.open("", "_blank");
  if (!tab) {
    throw new ApiRequestError("Allow pop-ups for this site to view documents.", 400, "BLOCKED");
  }
  tab.opener = null;
  try {
    tab.location.href = await fetchLink(doc, dataset, true);
  } catch (e) {
    tab.close();
    throw e;
  }
}
