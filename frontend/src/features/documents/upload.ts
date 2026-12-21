/**
 * Document upload (US-13, ADR-0007): presigned PUT, then a server-side `complete` that checks
 * magic bytes and size. The checks here only give fast feedback; the server decides.
 */
import { api } from "@/api/client";
import { ApiRequestError, toApiRequestError } from "@/api/errors";
import type { DevDataset } from "@/features/auth/devSession";

import { addFixtureDocument } from "./fixtures";

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024; // backend MAX_UPLOAD_BYTES
const ALLOWED = new Map([
  ["application/pdf", [".pdf"]],
  ["image/png", [".png"]],
  ["image/jpeg", [".jpg", ".jpeg"]],
]);
export const ACCEPT = [...ALLOWED.keys(), ...[...ALLOWED.values()].flat()].join(",");

/** Why a file is rejected before upload, or null if it may be sent. */
export function validateFile(file: File): string | null {
  const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
  const typeOk = ALLOWED.get(file.type)?.includes(ext) ?? false;
  if (!typeOk) return "Only PDF, JPG and PNG files can be uploaded.";
  if (file.size > MAX_UPLOAD_BYTES) return "This file is larger than 10 MB.";
  if (file.size === 0) return "This file is empty.";
  return null;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** PUT the file to storage. XMLHttpRequest, because fetch cannot report upload progress. */
function putFile(url: string, file: File, onProgress: (percent: number) => void): Promise<void> {
  return new Promise((resolve, reject) => {
    const failed = (status: number) =>
      reject(new ApiRequestError("The file could not be uploaded.", status, "UPLOAD_FAILED"));
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    xhr.setRequestHeader("Content-Type", file.type); // part of the signature
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress((e.loaded / e.total) * 100);
    };
    xhr.onload = () => (xhr.status >= 200 && xhr.status < 300 ? resolve() : failed(xhr.status));
    xhr.onerror = () => failed(0);
    xhr.send(file);
  });
}

/** Upload one file to an item, reporting progress from 0 to 100. */
export async function uploadDocument(
  itemId: string,
  file: File,
  dataset: DevDataset | null,
  onProgress: (percent: number) => void,
): Promise<void> {
  if (dataset) {
    const steps = 10;
    for (let i = 1; i <= steps; i++) {
      await new Promise((resolve) => setTimeout(resolve, 60 + Math.min(file.size / 1e5, 120)));
      onProgress((i / steps) * 100);
    }
    addFixtureDocument(itemId, file);
    return;
  }

  const started = await api.POST("/api/v1/items/{item_id}/documents", {
    params: { path: { item_id: itemId } },
    body: { filename: file.name, content_type: file.type, size_bytes: file.size },
  });
  if (started.error !== undefined || !started.data) {
    throw toApiRequestError(started.error, started.response);
  }
  await putFile(started.data.upload_url, file, onProgress);
  const completed = await api.POST("/api/v1/documents/{document_id}/complete", {
    params: { path: { document_id: started.data.document_id } },
  });
  if (completed.error !== undefined) throw toApiRequestError(completed.error, completed.response);
}
