import clsx from "clsx";
import { useCallback, useId, useState, type DragEvent } from "react";

import { AlertIcon, CheckCircleIcon, CloseIcon, FileIcon, UploadIcon } from "@/components/icons";
import { useDataset } from "@/features/items/api";

import { ACCEPT, formatBytes, uploadDocument, validateFile } from "./upload";

export type Upload = {
  key: string;
  file: File;
  status: "uploading" | "done" | "error";
  progress: number;
  error?: string;
};

/** Upload state for one item, owned by the screen so it survives wizard steps. */
export function useUploads(itemId: string) {
  const dataset = useDataset();
  const [uploads, setUploads] = useState<Upload[]>([]);
  const patch = (key: string, change: Partial<Upload>) =>
    setUploads((list) => list.map((u) => (u.key === key ? { ...u, ...change } : u)));

  const start = useCallback(
    (upload: Upload) => {
      uploadDocument(itemId, upload.file, dataset, (progress) => patch(upload.key, { progress }))
        .then(() => patch(upload.key, { status: "done", progress: 100 }))
        .catch((e: unknown) =>
          patch(upload.key, {
            status: "error",
            error: e instanceof Error ? e.message : "Upload failed.",
          }),
        );
    },
    [itemId, dataset],
  );

  const add = (files: FileList | File[]) => {
    const fresh = [...files].map<Upload>((file) => {
      const error = validateFile(file);
      return {
        key: `${file.name}-${file.size}-${crypto.randomUUID()}`,
        file,
        status: error ? "error" : "uploading",
        progress: 0,
        error: error ?? undefined,
      };
    });
    setUploads((list) => [...list, ...fresh]);
    fresh.filter((u) => u.status === "uploading").forEach(start);
  };

  const remove = (key: string) => setUploads((list) => list.filter((u) => u.key !== key));
  const retry = (key: string) => {
    const u = uploads.find((x) => x.key === key);
    if (!u || validateFile(u.file)) return;
    patch(key, { status: "uploading", progress: 0, error: undefined });
    start(u);
  };
  const busy = uploads.some((u) => u.status === "uploading");
  return { uploads, add, remove, retry, busy };
}

type Props = ReturnType<typeof useUploads> & { label?: string };

/** Drag-and-drop (or browse) uploader with per-file progress and errors (US-13, RT-234). */
export function DocumentUploader({ uploads, add, remove, retry, label = "Documents" }: Props) {
  const inputId = useId();
  const hintId = useId();
  const [over, setOver] = useState(false);

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    if (e.dataTransfer.files.length) add(e.dataTransfer.files);
  };

  return (
    <div>
      <p className="font-semibold">{label}</p>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        className={clsx(
          "mt-2 rounded-xl border-2 border-dashed px-4 py-8 text-center transition",
          over ? "border-brand-600 bg-brand-50" : "border-slate-300 bg-slate-50",
        )}
      >
        <UploadIcon className="mx-auto h-8 w-8 text-brand-600" />
        <p className="mt-2 text-slate-700">
          Drag &amp; drop files here or{" "}
          <label
            htmlFor={inputId}
            className="cursor-pointer font-semibold text-brand-600 underline-offset-2 hover:underline"
          >
            browse files
          </label>
        </p>
        <p id={hintId} className="mt-1 text-sm text-slate-500">
          PDF, JPG, PNG (max 10 MB each)
        </p>
        <input
          id={inputId}
          type="file"
          multiple
          accept={ACCEPT}
          aria-describedby={hintId}
          className="sr-only"
          onChange={(e) => {
            if (e.target.files?.length) add(e.target.files);
            e.target.value = "";
          }}
        />
      </div>

      {uploads.length > 0 && (
        <ul aria-label="Selected files" className="mt-3 space-y-2">
          {uploads.map((u) => (
            <li key={u.key} className="rounded-lg border border-slate-200 bg-white p-3">
              <div className="flex items-start gap-3">
                <FileIcon className="mt-0.5 h-5 w-5 shrink-0 text-slate-500" />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{u.file.name}</p>
                  <p className="text-sm text-slate-500">{formatBytes(u.file.size)}</p>
                  {u.status === "uploading" && (
                    <div
                      role="progressbar"
                      aria-label={`Uploading ${u.file.name}`}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={Math.round(u.progress)}
                      className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-200"
                    >
                      <div
                        className="h-full rounded-full bg-brand-600 transition-[width]"
                        style={{ width: `${u.progress}%` }}
                      />
                    </div>
                  )}
                  {u.status === "done" && (
                    <p className="mt-1 flex items-center gap-1 text-sm text-status-healthy">
                      <CheckCircleIcon className="h-4 w-4" />
                      Uploaded
                    </p>
                  )}
                  {u.status === "error" && (
                    <p className="mt-1 flex items-center gap-1 text-sm text-status-expired">
                      <AlertIcon className="h-4 w-4 shrink-0" />
                      {u.error}
                      {!validateFile(u.file) && (
                        <button
                          type="button"
                          onClick={() => retry(u.key)}
                          className="ml-2 font-semibold underline"
                        >
                          Retry
                        </button>
                      )}
                    </p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => remove(u.key)}
                  disabled={u.status === "uploading"}
                  className="rounded p-1 text-slate-500 hover:bg-slate-100 disabled:opacity-40"
                  aria-label={`Remove ${u.file.name}`}
                >
                  <CloseIcon className="h-4 w-4" />
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <p aria-live="polite" className="sr-only">
        {uploads.filter((u) => u.status === "done").length} of {uploads.length} files uploaded
      </p>
    </div>
  );
}
