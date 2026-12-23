import clsx from "clsx";
import { useEffect, useId, useRef, type FormEvent, type ReactNode } from "react";

/** A modal form. Mount it to open it, and unmount it to close it. */
export function FormDialog({
  title,
  description,
  error,
  submitLabel,
  danger = false,
  busy,
  onSubmit,
  onClose,
  children,
}: {
  title: string;
  description?: ReactNode;
  error?: string | null;
  submitLabel: string;
  /** Red button, for what cannot be undone. */
  danger?: boolean;
  busy: boolean;
  onSubmit: () => void;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal(); // traps focus, and gives it back when closed
    return () => dialog?.close();
  }, []);

  function submit(e: FormEvent) {
    e.preventDefault();
    onSubmit();
  }

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="w-[calc(100%-2rem)] max-w-md rounded-2xl p-0 shadow-xl backdrop:bg-slate-900/50"
    >
      <form noValidate onSubmit={submit} className="space-y-4 p-6">
        <div>
          <h2 id={titleId} className="text-xl font-semibold text-slate-900">
            {title}
          </h2>
          {description && <p className="mt-1 text-sm text-slate-600">{description}</p>}
        </div>
        {error && (
          <p
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-medium text-status-expired"
          >
            {error}
          </p>
        )}
        {children}
        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy}
            className={clsx(
              "rounded-lg px-4 py-2 text-sm font-semibold text-white disabled:opacity-60",
              danger ? "bg-red-700 hover:bg-red-800" : "bg-brand-600 hover:bg-brand-700",
            )}
          >
            {submitLabel}
          </button>
        </div>
      </form>
    </dialog>
  );
}
