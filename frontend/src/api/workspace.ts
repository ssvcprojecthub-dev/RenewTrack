import { authorizedFetch } from "./client";
import { toApiRequestError } from "./errors";

export type Category = { id: string; name: string; is_custom: boolean };
export type LocationItem = {
  id: string;
  name: string;
  address: string | null;
  timezone: string;
  manager_membership_id: string | null;
  created_at: string;
};
export type Member = {
  id: string;
  user_id: string;
  email: string;
  name: string;
  role: string;
  status: string;
  location_ids: string[];
  created_at: string;
};
export type Invite = {
  id: string;
  email: string;
  role: string;
  location_ids: string[];
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  created_at: string;
};
export type OrgInfo = {
  id: string;
  name: string;
  plan: string;
  default_timezone: string;
  status_thresholds: Record<string, number>;
  created_at: string;
};
/** How many active items someone is responsible for at one location. */
export type MemberItems = { location_id: string; location_name: string; items: number };
export type TemplateItem = {
  id: string;
  title: string;
  category: string;
  default_cycle: string;
  default_custom_days: number | null;
  hint: string | null;
  already_there: boolean;
};
export type Template = {
  id: string;
  industry: string;
  name: string;
  description: string | null;
  items: TemplateItem[];
};
export type ItemDetail = {
  id: string;
  title: string;
  location_id: string;
  category_id: string;
  responsible_user_id: string;
  expiry_date: string;
  issue_date: string | null;
  cycle_type: string;
  cycle_custom_days: number | null;
  status: "expired" | "expiring_7" | "expiring_30" | "expiring_90" | "healthy" | "archived";
  days_until_expiry: number;
  issuing_authority: string | null;
  reference_number: string | null;
  cost: string | null;
  notes: string | null;
  tags: string[];
  archived: boolean;
  archived_at: string | null;
};
export type ItemCycle = {
  id: string;
  issue_date: string | null;
  expiry_date: string;
  is_current: boolean;
  renewed_at: string | null;
  created_at: string;
};
export type CalendarData = {
  month: string;
  days: { date: string; count: number; items: { id: string; title: string; status: string }[] }[];
};
export type NotificationItem = {
  id: string;
  item_id: string | null;
  kind: string;
  message: string;
  read_at: string | null;
  created_at: string;
};
export type ReminderRule = {
  offsets_days: number[];
  overdue_repeat_days: number;
  escalate_owner_after_days: number;
};
export type ItemReminderRule = ReminderRule & { custom: boolean };
export type AuditEntry = {
  id: number;
  actor_user_id: string | null;
  actor_name: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  /** The person or location, as it is called now. */
  entity_name: string | null;
  /** The item, also of a document. */
  item_id: string | null;
  item_title: string | null;
  changes: Record<string, unknown> | null;
  ip: string | null;
  created_at: string;
};
export type ImportJob = {
  id: string;
  status: string;
  rows_total: number;
  rows_imported: number;
  rows_failed: number;
  report: { line: number; errors: string[] }[];
};

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await authorizedFetch((authorization) =>
    fetch(path, {
      ...init,
      credentials: "include",
      headers: { ...Object.fromEntries(headers), ...authorization },
    }),
  );
  if (response.status === 204) return undefined as T;
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw toApiRequestError(body, response);
  return body as T;
}

export async function apiDownload(path: string, filename: string): Promise<void> {
  const response = await authorizedFetch((headers) =>
    fetch(path, { credentials: "include", headers }),
  );
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    throw toApiRequestError(body, response);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
