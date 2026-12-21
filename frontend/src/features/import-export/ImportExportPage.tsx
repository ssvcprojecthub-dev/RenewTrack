import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { apiDownload, apiRequest, type ImportJob } from "@/api/workspace";
import { UploadIcon } from "@/components/icons";

// US-11, US-19
export function ImportExportPage() {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fileId = useId();

  const upload = useMutation({
    mutationFn: (f: File) => {
      const form = new FormData();
      form.append("file", f);
      return apiRequest<ImportJob>("/api/v1/items/import", { method: "POST", body: form });
    },
    onSuccess: (job) => {
      setResult(job);
      setError(null);
      setFile(null);
      void qc.invalidateQueries({ queryKey: ["items"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Import failed."),
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!file) return setError("Choose a CSV file to upload.");
    upload.mutate(file);
  }

  return (
    <section aria-labelledby="page-title" className="mx-auto max-w-4xl">
      <p className="text-sm font-medium text-slate-500">Data</p>
      <h1 id="page-title" className="mt-1 text-2xl font-semibold sm:text-[2rem] sm:leading-10">
        Import &amp; Export
      </h1>
      <p className="mt-1 text-slate-600">
        Bulk-import up to 500 compliance items via CSV or export your active items.
      </p>

      <div className="mt-6 grid gap-6 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-base font-semibold">Export items</h2>
          <p className="mt-1 text-sm text-slate-600">
            Download active compliance items as a formula-safe CSV spreadsheet.
          </p>
          <div className="mt-5 flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() =>
                void apiDownload("/api/v1/items/export", "renewtrack-items.csv").catch((e) =>
                  setError(e instanceof Error ? e.message : "Export failed."),
                )
              }
              className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
            >
              Export CSV
            </button>
            <button
              type="button"
              onClick={() =>
                void apiDownload("/api/v1/items/import/sample", "renewtrack-sample.csv").catch(
                  (e) => setError(e instanceof Error ? e.message : "Download failed."),
                )
              }
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              Sample CSV
            </button>
          </div>
        </div>

        <form
          onSubmit={onSubmit}
          className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
        >
          <h2 className="text-base font-semibold">Import from CSV</h2>
          <label htmlFor={fileId} className="mt-3 block text-sm font-medium text-slate-700">
            CSV file (max 2 MB, 500 rows)
          </label>
          <input
            id={fileId}
            type="file"
            accept=".csv,text/csv"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="mt-1.5 block w-full text-sm text-slate-700 file:mr-3 file:rounded-md file:border file:border-slate-300 file:bg-slate-50 file:px-3 file:py-1.5 file:text-sm file:font-medium"
          />
          <button
            type="submit"
            disabled={upload.isPending}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
          >
            <UploadIcon className="h-4 w-4" />
            {upload.isPending ? "Importing…" : "Upload & import"}
          </button>
        </form>
      </div>

      {error && (
        <p
          role="alert"
          className="mt-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm font-medium text-status-expired"
        >
          {error}
        </p>
      )}

      {result && (
        <div
          role="status"
          className="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <h2 className="text-base font-semibold">Import summary</h2>
          <p className="mt-1 text-sm text-slate-700">
            Total: <strong>{result.rows_total}</strong> · Imported:{" "}
            <strong className="text-status-healthy">{result.rows_imported}</strong> · Failed:{" "}
            <strong className={result.rows_failed ? "text-status-expired" : ""}>
              {result.rows_failed}
            </strong>
          </p>
          {result.report.length > 0 && (
            <ul className="mt-3 space-y-1 text-xs text-status-expired">
              {result.report.map((r) => (
                <li key={r.line}>
                  Line {r.line}: {r.errors.join("; ")}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
