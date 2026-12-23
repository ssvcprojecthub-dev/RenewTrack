/**
 * Next-expiry suggestion: a copy of backend/app/domain/recurrence.py
 * (05-domain-rules §2). The result is only a suggestion; the user confirms the date on the
 * renewed certificate, and the server validates what is sent.
 */
import { addDays, format, getDaysInMonth, isValid, parseISO } from "date-fns";

import type { CycleType } from "@/features/items/types";

export const CYCLE_LABEL: Record<CycleType, string> = {
  none: "One-off (no fixed cycle)",
  monthly: "Monthly (1 month)",
  quarterly: "Quarterly (3 months)",
  yearly: "Annual (12 months)",
  custom: "Custom interval",
};

const MONTHS: Partial<Record<CycleType, number>> = { monthly: 1, quarterly: 3, yearly: 12 };

/** Add months with the sticky end-of-month rule: clamp, and month-end stays month-end. */
export function addMonthsSticky(isoDate: string, months: number): string {
  const d = parseISO(isoDate);
  const total = d.getFullYear() * 12 + d.getMonth() + months;
  const year = Math.floor(total / 12);
  const month = total % 12;
  const last = getDaysInMonth(new Date(year, month, 1));
  const wasMonthEnd = d.getDate() === getDaysInMonth(d);
  const day = wasMonthEnd ? last : Math.min(d.getDate(), last);
  return format(new Date(year, month, day), "yyyy-MM-dd");
}

/**
 * Suggested next expiry, or null when the user must enter it: one-off, unknown custom days, a
 * date that is still being typed, or past the last date there is (year 9999).
 */
export function suggestNextExpiry(
  previousExpiry: string,
  cycle: CycleType,
  customDays?: number | null,
): string | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(previousExpiry) || !isValid(parseISO(previousExpiry)))
    return null;
  const next = calculate(previousExpiry, cycle, customDays);
  return next?.length === 10 ? next : null;
}

function calculate(previousExpiry: string, cycle: CycleType, customDays?: number | null) {
  if (cycle === "custom") {
    return customDays && customDays > 0
      ? format(addDays(parseISO(previousExpiry), customDays), "yyyy-MM-dd")
      : null;
  }
  const months = MONTHS[cycle];
  return months ? addMonthsSticky(previousExpiry, months) : null;
}
