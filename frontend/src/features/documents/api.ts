import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/client";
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
