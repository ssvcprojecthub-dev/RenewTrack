import { addDays, format, parseISO } from "date-fns";

/**
 * Format an API calendar date ("2027-03-31"). parseISO reads a date-only string as local
 * midnight, so the calendar day never shifts with the browser's time zone.
 */
export function formatDate(isoDate: string): string {
  return format(parseISO(isoDate), "d MMM yyyy");
}

/**
 * Human wording for the server-computed days_until_expiry. The server evaluates this in the
 * location's time zone (05-domain-rules §1), so the client never recomputes it.
 */
export function describeDaysLeft(days: number): string {
  if (days < -1) return `Expired ${-days} days ago`;
  if (days === -1) return "Expired yesterday";
  if (days === 0) return "Expires today";
  if (days === 1) return "Expires tomorrow";
  return `Expires in ${days} days`;
}

/** The browser's local calendar date `days` from today, as an API date string. */
export function localDatePlus(days: number, now: Date = new Date()): string {
  return format(addDays(now, days), "yyyy-MM-dd");
}

/** "Good morning" / "Good afternoon" / "Good evening" for the browser's local time. */
export function greeting(now: Date = new Date()): string {
  const h = now.getHours();
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}
