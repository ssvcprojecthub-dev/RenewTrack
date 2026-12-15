import clsx from "clsx";

export type ItemStatus =
  "expired" | "expiring_7" | "expiring_30" | "expiring_90" | "healthy" | "archived";

// Colour + text label + icon: never colour alone (PRD §12.3, WCAG 1.4.1).
export const STATUS_META: Record<ItemStatus, { label: string; icon: string; className: string }> = {
  expired: { label: "Expired", icon: "⛔", className: "bg-status-expired" },
  expiring_7: { label: "Expiring in 7 days", icon: "⚠", className: "bg-status-exp7" },
  expiring_30: { label: "Expiring in 30 days", icon: "⏳", className: "bg-status-exp30" },
  expiring_90: { label: "Expiring in 90 days", icon: "🗓", className: "bg-status-exp90" },
  healthy: { label: "Healthy", icon: "✓", className: "bg-status-healthy" },
  archived: { label: "Archived", icon: "🗄", className: "bg-status-archived" },
};

export function StatusBadge({ status }: { status: ItemStatus }) {
  const m = STATUS_META[status];
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1 rounded px-2 py-0.5 text-sm text-white",
        m.className,
      )}
    >
      <span aria-hidden="true">{m.icon}</span>
      {m.label}
    </span>
  );
}
