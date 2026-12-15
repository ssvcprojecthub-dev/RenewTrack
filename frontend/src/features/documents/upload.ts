/**
 * Document upload (US-13, ADR-0007): presigned PUT, then a server-side `complete` that checks
 * magic bytes and size. The checks here only give fast feedback; the server decides.
 */
import { ApiRequestError } from "@/api/errors";
import type { DevDataset } from "@/features/auth/devSession";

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

/**
 * Upload one file to an item, reporting progress from 0 to 100.
 * TODO(US-13, RT-231): the document endpoints have no request/response schema yet
 * (POST /items/{id}/documents, POST /documents/{id}/complete). Until they do, only the
 * dev fixture session can upload; a real session gets a clear error.
 */
export async function uploadDocument(
  _itemId: string,
  file: File,
  dataset: DevDataset | null,
  onProgress: (percent: number) => void,
): Promise<void> {
  if (!dataset) {
    throw new ApiRequestError("Document upload is not available yet.", 501, "NOT_IMPLEMENTED");
  }
  const steps = 10;
  for (let i = 1; i <= steps; i++) {
    await new Promise((resolve) => setTimeout(resolve, 60 + Math.min(file.size / 1e5, 120)));
    onProgress((i / steps) * 100);
  }
}
