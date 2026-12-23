import { FormDialog } from "@/components/FormDialog";

/** Confirm archiving an item (US-07). */
export function ArchiveDialog({
  title,
  error,
  busy,
  onConfirm,
  onClose,
}: {
  title: string;
  error?: string;
  busy: boolean;
  onConfirm: () => void;
  onClose: () => void;
}) {
  return (
    <FormDialog
      title={`Archive ${title}?`}
      error={error}
      busy={busy}
      submitLabel={busy ? "Archiving…" : "Archive"}
      onSubmit={onConfirm}
      onClose={onClose}
    >
      <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
        <li>It leaves your lists and calendar, and no more reminders are sent for it.</li>
        <li>Its history and documents are kept.</li>
        <li>You can unarchive it later.</li>
      </ul>
    </FormDialog>
  );
}
