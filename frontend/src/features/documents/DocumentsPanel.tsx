import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { FileIcon } from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { useDataset } from "@/features/items/api";
import { formatDate } from "@/lib/dates";

import { documentsKey, downloadDocument, useDocuments, type ItemDocument } from "./api";
import { DocumentUploader, useUploads } from "./DocumentUploader";
import { formatBytes } from "./upload";

/** An item's documents: list, download and add (US-13, US-14). */
export function DocumentsPanel({ itemId, canUpload }: { itemId: string; canUpload: boolean }) {
  const dataset = useDataset();
  const client = useQueryClient();
  const documents = useDocuments(itemId);
  const uploads = useUploads(itemId, {
    onUploaded: () => void client.invalidateQueries({ queryKey: documentsKey(dataset, itemId) }),
  });
  const [failed, setFailed] = useState<{ id: string; message: string } | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const onDownload = async (doc: ItemDocument) => {
    setFailed(null);
    setBusyId(doc.id);
    try {
      await downloadDocument(doc, dataset);
    } catch (e) {
      setFailed({ id: doc.id, message: e instanceof Error ? e.message : "Download failed." });
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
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
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{doc.original_name}</p>
                <p className="text-sm text-slate-500">
                  {formatBytes(doc.size_bytes)} · Added {formatDate(doc.created_at.slice(0, 10))}
                </p>
                {failed?.id === doc.id && (
                  <p role="alert" className="text-sm font-medium text-status-expired">
                    {failed.message}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => void onDownload(doc)}
                disabled={busyId === doc.id}
                aria-label={`Download ${doc.original_name}`}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold hover:bg-slate-50 disabled:opacity-60"
              >
                {busyId === doc.id ? "Downloading…" : "Download"}
              </button>
            </li>
          ))}
        </ul>
      )}
      {canUpload && <DocumentUploader {...uploads} label="Add documents" />}
    </div>
  );
}
