import { useEffect, useRef, useState } from "react";

import { FormDialog } from "@/components/FormDialog";
import { FileIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { useDataset } from "@/features/items/api";
import { formatDate } from "@/lib/dates";

import {
  downloadDocument,
  useDeleteDocument,
  useDocuments,
  useRefreshDocuments,
  viewDocument,
  type ItemDocument,
} from "./api";
import { DocumentUploader, useUploads } from "./DocumentUploader";
import { formatBytes } from "./upload";

/** An item's documents: list, view, download, add and delete (US-13 to US-15). */
export function DocumentsPanel({
  itemId,
  canUpload,
  canDelete,
}: {
  itemId: string;
  canUpload: boolean;
  canDelete: boolean;
}) {
  const dataset = useDataset();
  const refresh = useRefreshDocuments(itemId);
  const documents = useDocuments(itemId);
  const uploads = useUploads(itemId, {
    onUploaded: () => void refresh(),
  });
  const [failed, setFailed] = useState<{ id: string; message: string } | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);

  const remove = useDeleteDocument(itemId);
  const [deleting, setDeleting] = useState<ItemDocument | null>(null);
  const [deletedName, setDeletedName] = useState<string | null>(null);
  const deletedRef = useRef<HTMLParagraphElement>(null);
  // The button that had the focus is gone.
  useEffect(() => {
    if (deletedName) deletedRef.current?.focus();
  }, [deletedName]);

  const askToDelete = (doc: ItemDocument) => {
    remove.reset();
    setDeletedName(null);
    setDeleting(doc);
  };
  const onDelete = (doc: ItemDocument) =>
    remove.mutate(doc, {
      onSuccess: () => {
        // It should not still say "Uploaded" below.
        uploads.uploads
          .filter((u) => u.status === "done" && u.file.name === doc.original_name)
          .forEach((u) => uploads.remove(u.key));
        setDeleting(null);
        setDeletedName(doc.original_name);
      },
    });

  const attempt = async (doc: ItemDocument, open: typeof viewDocument) => {
    setFailed(null);
    try {
      await open(doc, dataset);
    } catch (e) {
      setFailed({
        id: doc.id,
        message: e instanceof Error ? e.message : "The document could not be opened.",
      });
    }
  };
  const onDownload = async (doc: ItemDocument) => {
    setDownloadingId(doc.id);
    await attempt(doc, downloadDocument);
    setDownloadingId(null);
  };

  return (
    <div className="space-y-6">
      {deletedName && (
        <p ref={deletedRef} tabIndex={-1} role="status" className="font-medium text-slate-800">
          {deletedName} was deleted.
        </p>
      )}
      {documents.isPending ? (
        <p aria-busy="true" className="text-slate-600">
          Loading documents…
        </p>
      ) : documents.isError ? (
        <QueryError error={documents.error} onRetry={() => void documents.refetch()} />
      ) : documents.data.length === 0 ? (
        <p className="text-slate-600">No documents yet.</p>
      ) : (
        <ul
          aria-label="Documents"
          className="divide-y divide-slate-200 rounded-lg border border-slate-200"
        >
          {documents.data.map((doc) => (
            <li key={doc.id} className="flex flex-wrap items-center gap-3 p-3">
              <FileIcon className="h-5 w-5 shrink-0 text-slate-500" />
              <div className="min-w-0 flex-1 basis-48">
                <p className="truncate font-medium">{doc.original_name}</p>
                <p className="text-sm text-slate-500">
                  {formatBytes(doc.size_bytes)} · Added {formatDate(doc.created_at.slice(0, 10))}
                  {doc.uploaded_by_name && ` by ${doc.uploaded_by_name}`}
                </p>
                {failed?.id === doc.id && (
                  <p role="alert" className="text-sm font-medium text-status-expired">
                    {failed.message}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => void attempt(doc, viewDocument)}
                aria-label={`View ${doc.original_name} in a new tab`}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold hover:bg-slate-50"
              >
                View
              </button>
              <button
                type="button"
                onClick={() => void onDownload(doc)}
                disabled={downloadingId === doc.id}
                aria-label={`Download ${doc.original_name}`}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold hover:bg-slate-50 disabled:opacity-60"
              >
                {downloadingId === doc.id ? "Downloading…" : "Download"}
              </button>
              {canDelete && (
                <button
                  type="button"
                  onClick={() => askToDelete(doc)}
                  aria-label={`Delete ${doc.original_name}`}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold text-status-expired hover:bg-red-50"
                >
                  Delete
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {canUpload && <DocumentUploader {...uploads} label="Add documents" />}
      {deleting && (
        <FormDialog
          title={`Delete ${deleting.original_name}?`}
          error={remove.error?.message}
          submitLabel={remove.isPending ? "Deleting…" : "Delete"}
          danger
          busy={remove.isPending}
          onSubmit={() => onDelete(deleting)}
          onClose={() => setDeleting(null)}
        >
          <p className="text-sm text-slate-700">
            Nobody will be able to open it any more, and you cannot undo this. The item&apos;s
            activity keeps a record that you deleted it.
          </p>
        </FormDialog>
      )}
    </div>
  );
}
