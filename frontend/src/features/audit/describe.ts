import type { AuditEntry } from "@/api/workspace";
import { formatDate } from "@/lib/dates";
import { CYCLE_LABEL } from "@/lib/recurrence";

/** What follows the name of the person who did it. */
const ACTION: Record<string, string> = {
  "item.created": "added this item",
  "item.updated": "edited this item",
  "item.renewed": "renewed this item",
  "item.acknowledged": "is working on the overdue renewal",
  "item.archived": "archived this item",
  "item.unarchived": "unarchived this item",
  "item.reminders_updated": "changed when reminders are sent",
  "items.imported": "imported items from a file",
  "template.applied": "added items from an industry template",
  "document.uploaded": "uploaded a document",
  "document.deleted": "deleted a document",
  "auth.registered": "created the organization",
  "auth.email_verified": "confirmed their email address",
  "auth.login": "signed in",
  "auth.password_changed": "changed their password",
  "auth.password_reset": "reset their password",
  "member.updated": "changed a team member",
  "invite.created": "invited someone",
  "invite.resent": "sent an invitation again",
  "invite.revoked": "withdrew an invitation",
  "invite.accepted": "joined the team",
  "location.created": "added a location",
  "location.updated": "edited a location",
  "location.deleted": "deleted a location",
  "org.updated": "changed the organization settings",
  "org.status_thresholds_updated": "changed when items count as expiring",
  "settings.reminders_updated": "changed the reminder schedule",
};
const FIELD: Record<string, string> = {
  title: "Title",
  category_id: "Category",
  responsible_user_id: "Responsible person",
  cycle_type: "Renewal cycle",
  cycle_custom_days: "Days between renewals",
  issuing_authority: "Issuing authority",
  reference_number: "Reference number",
  cost: "Cost",
  tags: "Tags",
  expiry_date: "Expiry date",
  issue_date: "Issue date",
  offsets_days: "Days before expiry",
  overdue_repeat_days: "Repeat overdue every (days)",
  escalate_owner_after_days: "Escalate to owner after (days)",
  name: "Name",
  email: "Email",
  address: "Address",
  timezone: "Time zone",
  default_timezone: "Time zone",
  manager_membership_id: "Manager",
  role: "Role",
  status: "Status",
  location_ids: "Locations",
  status_thresholds: "Expiring within (days)",
  imported: "Added",
  failed: "Not added",
  created_count: "Added",
};

/** On an item's own page: "renewed this item". */
export function describeAction(entry: AuditEntry): string {
  return ACTION[entry.action] ?? entry.action;
}

/** Where many things are listed: "Asha renewed an item". */
export function describeEvent(entry: AuditEntry): { who: string; what: string } {
  if (entry.action === "auth.locked") {
    return {
      who: entry.entity_name ?? "Someone",
      what: "was locked out after too many wrong passwords",
    };
  }
  return {
    who: entry.actor_name ?? "Someone",
    what: describeAction(entry).replace("this item", "an item"),
  };
}

/** One line per changed field. `names` has the people, places and categories by id. */
export function describeChanges(entry: AuditEntry, names: Map<string, string>): string[] {
  let changes = entry.changes ?? {};
  if (entry.entity_type === "document") return changes.name ? [String(changes.name)] : [];
  // This entry holds the old and new values themselves.
  if (entry.action === "org.status_thresholds_updated") changes = { status_thresholds: changes };
  return Object.entries(changes).flatMap(([field, value]) => {
    if (field === "notes") return ["Notes changed"]; // too long to compare here
    if (!FIELD[field]) return [];
    if (typeof value !== "object" || value === null) {
      // What something new started with. An item's own page shows that already.
      return entry.entity_type === "compliance_item"
        ? []
        : [`${FIELD[field]}: ${show(field, value, names)}`];
    }
    const { from, to } = value as { from?: unknown; to?: unknown };
    return [`${FIELD[field]}: ${show(field, from, names)} → ${show(field, to, names)}`];
  });
}

function show(field: string, value: unknown, names: Map<string, string>): string {
  if (value === null || value === undefined) return "—";
  if (Array.isArray(value)) {
    const each = field.endsWith("_ids") ? value.map((id) => names.get(id) ?? "unknown") : value;
    return each.join(", ") || "—";
  }
  if (typeof value === "object") {
    return Object.values(value)
      .sort((a, b) => a - b)
      .join(", ");
  }
  const text = String(value);
  if (field.endsWith("_date")) return formatDate(text);
  if (field === "cycle_type") return (CYCLE_LABEL as Record<string, string>)[text] ?? text;
  if (field === "title") return `“${text}”`;
  if (field.endsWith("_id")) return names.get(text) ?? "unknown";
  return text;
}
