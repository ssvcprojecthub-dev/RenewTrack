import clsx from "clsx";
import type { ComponentType, SVGProps } from "react";

import {
  AlertIcon,
  ArchiveIcon,
  CalendarIcon,
  CalendarRangeIcon,
  CheckCircleIcon,
  ClockIcon,
} from "./icons";

export type ItemStatus =
  "expired" | "expiring_7" | "expiring_30" | "expiring_90" | "healthy" | "archived";

type StatusMeta = {
  label: string;
  Icon: ComponentType<SVGProps<SVGSVGElement>>;
  /** Text colour (≥4.5:1 on the soft background). */
  text: string;
  /** Soft tinted background and border. */
  soft: string;
  border: string;
  /** Solid colour for charts. Always shown next to a text label. */
  chart: string;
};

// Colour + text label + icon: never colour alone (PRD §12.3, WCAG 1.4.1).
export const STATUS_META: Record<ItemStatus, StatusMeta> = {
  expired: {
    label: "Expired",
    Icon: AlertIcon,
    text: "text-status-expired",
    soft: "bg-red-50",
    border: "border-red-200",
    chart: "#dc2626",
  },
  expiring_7: {
    label: "Expiring in 7 days",
    Icon: ClockIcon,
    text: "text-status-exp7",
    soft: "bg-orange-50",
    border: "border-orange-200",
    chart: "#f97316",
  },
  expiring_30: {
    label: "Expiring in 30 days",
    Icon: CalendarIcon,
    text: "text-status-exp30",
    soft: "bg-amber-50",
    border: "border-amber-200",
    chart: "#f59e0b",
  },
  expiring_90: {
    label: "Expiring in 90 days",
    Icon: CalendarRangeIcon,
    text: "text-status-exp90",
    soft: "bg-blue-50",
    border: "border-blue-200",
    chart: "#2e90fa",
  },
  healthy: {
    label: "Healthy",
    Icon: CheckCircleIcon,
    text: "text-status-healthy",
    soft: "bg-green-50",
    border: "border-green-200",
    chart: "#16a34a",
  },
  archived: {
    label: "Archived",
    Icon: ArchiveIcon,
    text: "text-status-archived",
    soft: "bg-slate-50",
    border: "border-slate-200",
    chart: "#98a2b3",
  },
};

export function StatusBadge({ status }: { status: ItemStatus }) {
  const m = STATUS_META[status];
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-2 py-0.5 text-xs font-medium",
        m.text,
        m.soft,
        m.border,
      )}
    >
      <m.Icon className="h-3.5 w-3.5" />
      {m.label}
    </span>
  );
}
