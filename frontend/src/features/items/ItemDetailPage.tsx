import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState, type ChangeEvent, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";

import { apiDownload, apiRequest, type ItemCycle, type ItemDetail } from "@/api/workspace";
import {
  ArchiveIcon,
  ArrowLeftIcon,
  CheckCircleIcon,
  FileIcon,
  UploadIcon,
} from "@/components/icons";
import { QueryError } from "@/components/QueryError";
import { StatusBadge } from "@/components/StatusBadge";
import { formatDate } from "@/lib/dates";

type DocItem = {
  id: string;
  item_id: string;
  original_name: string;
  content_type: string;
  size_bytes: number;
  status: string;
  created_at: string;
};

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

// US-07, US-09, US-13, US-14, US-15
export function ItemDetailPage() {
  const { itemId } = useParams();
  const qc = useQueryClient();
  const [newExpiry, setNewExpiry] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const renewId = useId();
  const fileId = useId();

  const item = useQuery({
    queryKey: ["item", itemId],
    queryFn: () => apiRequest<ItemDetail>(`/api/v1/items/${itemId}`),
    enabled: Boolean(itemId),
  });
  const history = useQuery({
    queryKey: ["item-history", itemId],
    queryFn: () => apiRequest<ItemCycle[]>(`/api/v1/items/${itemId}/history`),
    enabled: Boolean(itemId),
  });
  const docs = useQuery({
    queryKey: ["item-documents", itemId],
    queryFn: () => apiRequest<DocItem[]>(`/api/v1/items/${itemId}/documents`),
    enabled: Boolean(itemId),
  });

  const renew = useMutation({
    mutationFn: () =>
      apiRequest<ItemDetail>(`/api/v1/items/${itemId}/renew`, {
        method: "POST",
        body: JSON.stringify({ new_expiry_date: newExpiry }),
      }),
    onSuccess: () => {
      setNewExpiry("");
      setError(null);
      setNotice("Item renewed and a new cycle has been opened.");
      void qc.invalidateQueries({ queryKey: ["item", itemId] });
      void qc.invalidateQueries({ queryKey: ["item-history", itemId] });
      void qc.invalidateQueries({ queryKey: ["items"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Could not renew item."),
  });

  const toggleArchive = useMutation({
    mutationFn: (archived: boolean) =>
      apiRequest<ItemDetail>(`/api/v1/items/${itemId}/${archived ? "unarchive" : "archive"}`, {
        method: "POST",
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["item", itemId] });
      void qc.invalidateQueries({ queryKey: ["items"] });
    },
  });

  const deleteDoc = useMutation({
    mutationFn: (docId: string) =>
      apiRequest<void>(`/api/v1/documents/${docId}`, { method: "DELETE" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["item-documents", itemId] }),
    onError: (err) => setError(err instanceof Error ? err.message : "Could not delete document."),
  });

  async function onUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !itemId) return;
    setError(null);
    setNotice(null);
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      await apiRequest<DocItem>(`/api/v1/items/${itemId}/documents/upload`, {
        method: "POST",
        body: form,
      });
      setNotice(`Uploaded ${file.name}.`);
      void qc.invalidateQueries({ queryKey: ["item-documents", itemId] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not upload document.");
    } finally {
      setUploading(false);
    }
  }

  function onRenew(e: FormEvent) {
    e.preventDefault();
    if (!newExpiry) return setError("Choose a new expiry date.");
    renew.mutate();
  }

  if (item.isPending) return <p className="p-6 text-slate-600">Loading item…</p>;
  if (item.isError) return <QueryError error={item.error} onRetry={() => void item.refetch()} />;
  const d = item.data;

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-4xl">
      <Link
        to="/items"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
      >
        <ArrowLeftIcon className="h-4 w-4" />
        Back to items
      </Link>

      <div className="mt-3 flex flex-wrap items-start justify-between gap-4">
        <div>
          <StatusBadge status={d.status} />
          <h1 id="page-title" className="mt-2 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
            {d.title}
          </h1>
          <p className="mt-1 text-slate-600">
            Expires <time dateTime={d.expiry_date}>{formatDate(d.expiry_date)}</time>
            {d.reference_number ? ` · Ref: ${d.reference_number}` : ""}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to={`/items/${d.id}/edit`}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold hover:bg-slate-50"
          >
            Edit
          </Link>
          <button
            type="button"
            onClick={() => toggleArchive.mutate(d.archived)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold hover:bg-slate-50"
          >
            <ArchiveIcon className="h-4 w-4" />
            {d.archived ? "Unarchive" : "Archive"}
          </button>
        </div>
      </div>

      {notice && (
        <p
          role="status"
          className="mt-4 flex items-center gap-2 rounded-lg border border-green-200 bg-green-50 px-4 py-3 text-sm font-medium text-status-healthy"
        >
          <CheckCircleIcon className="h-4 w-4" />
          {notice}
        </p>
      )}
      {error && (
        <p
          role="alert"
          className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-status-expired"
        >
          {error}
        </p>
      )}

      <div className="mt-6 grid gap-6 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold">Details</h2>
          <dl className="mt-4 space-y-2.5 text-sm">
            <div className="flex justify-between gap-2">
              <dt className="text-slate-500">Cycle</dt>
              <dd className="font-medium capitalize">{d.cycle_type.replace("_", " ")}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-slate-500">Issuing authority</dt>
              <dd className="font-medium">{d.issuing_authority || "—"}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-slate-500">Days until expiry</dt>
              <dd className="font-medium tabular-nums">{d.days_until_expiry}</dd>
            </div>
            {d.notes && (
              <div className="pt-2">
                <dt className="text-slate-500">Notes</dt>
                <dd className="mt-1 whitespace-pre-wrap text-slate-800">{d.notes}</dd>
              </div>
            )}
          </dl>
        </div>

        <form
          onSubmit={onRenew}
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <h2 className="text-base font-semibold">Mark as renewed</h2>
          <p className="mt-1 text-sm text-slate-600">
            Closes the current cycle, cancels pending reminders, and opens a new validity period.
          </p>
          <label htmlFor={renewId} className="mt-4 block text-sm font-medium text-slate-700">
            New expiry date
          </label>
          <input
            id={renewId}
            type="date"
            value={newExpiry}
            onChange={(e) => setNewExpiry(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            disabled={renew.isPending}
            className="mt-4 w-full rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
          >
            {renew.isPending ? "Renewing…" : "Renew item"}
          </button>
        </form>
      </div>

      {/* Documents Vault (US-13, US-14, US-15) */}
      <div className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-3.5">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <FileIcon className="h-4 w-4 text-slate-500" />
            Evidence &amp; documents
          </h2>
          <div>
            <label
              htmlFor={fileId}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <UploadIcon className="h-3.5 w-3.5" />
              {uploading ? "Uploading…" : "Upload PDF/PNG/JPEG"}
            </label>
            <input
              id={fileId}
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
              disabled={uploading}
              onChange={(e) => void onUpload(e)}
              className="sr-only"
            />
          </div>
        </div>
        {docs.isPending ? (
          <p className="p-5 text-sm text-slate-600">Loading documents…</p>
        ) : (docs.data ?? []).length === 0 ? (
          <p className="p-5 text-sm text-slate-600">No documents attached yet.</p>
        ) : (
          <ul className="divide-y divide-slate-200 text-sm">
            {(docs.data ?? []).map((doc) => (
              <li key={doc.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                <div>
                  <p className="font-medium text-slate-900">{doc.original_name}</p>
                  <p className="text-xs text-slate-500">
                    {doc.content_type} · {formatBytes(doc.size_bytes)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      void apiDownload(
                        `/api/v1/documents/${doc.id}/download`,
                        doc.original_name,
                      ).catch((err) =>
                        setError(err instanceof Error ? err.message : "Could not download file."),
                      )
                    }
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-brand-700 hover:bg-brand-50"
                  >
                    Download
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      if (window.confirm(`Delete "${doc.original_name}"?`))
                        deleteDoc.mutate(doc.id);
                    }}
                    className="rounded-lg border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-red-50 hover:text-status-expired"
                  >
                    Delete
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="mt-6 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-200 px-5 py-3.5">
          <h2 className="text-base font-semibold">Renewal history</h2>
        </div>
        {history.isPending ? (
          <p className="p-5 text-slate-600">Loading history…</p>
        ) : (history.data ?? []).length === 0 ? (
          <p className="p-5 text-slate-600">No cycles recorded.</p>
        ) : (
          <ul className="divide-y divide-slate-200 text-sm">
            {(history.data ?? []).map((c) => (
              <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 p-4">
                <div>
                  <p className="font-medium text-slate-900">
                    Expires <time dateTime={c.expiry_date}>{formatDate(c.expiry_date)}</time>
                  </p>
                  <p className="text-xs text-slate-500">
                    {c.issue_date ? `Issued ${formatDate(c.issue_date)}` : "No issue date"}
                  </p>
                </div>
                <span
                  className={`rounded-md border px-2 py-0.5 text-xs font-medium ${
                    c.is_current
                      ? "border-blue-200 bg-blue-50 text-status-exp90"
                      : "border-slate-200 bg-slate-50 text-slate-600"
                  }`}
                >
                  {c.is_current ? "Current cycle" : "Renewed"}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
