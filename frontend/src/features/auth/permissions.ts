import type { Role } from "./AuthProvider";

/**
 * Client-side copy of backend/app/domain/permissions.py, used ONLY to choose what to show.
 * The API enforces the real matrix on every request.
 */
export type Permission =
  | "org.manage"
  | "users.manage"
  | "locations.manage"
  | "items.read"
  | "items.write"
  | "items.renew"
  | "documents.read"
  | "documents.write"
  | "documents.delete"
  | "data.import_export"
  | "audit.read";

const ITEM_WORK: readonly Permission[] = [
  "items.read",
  "items.write",
  "items.renew",
  "documents.read",
  "documents.write",
  "documents.delete",
];
const ADMIN: readonly Permission[] = [
  ...ITEM_WORK,
  "data.import_export",
  "users.manage",
  "locations.manage",
  "audit.read",
];

const GRANTS: Record<Role, readonly Permission[]> = {
  owner: [...ADMIN, "org.manage"],
  admin: ADMIN,
  manager: [...ITEM_WORK, "data.import_export"], // at their own locations
  staff: ITEM_WORK, // on items they are responsible for
  viewer: ["items.read", "documents.read"],
};

export function can(role: Role | null, permission: Permission): boolean {
  return role !== null && GRANTS[role].includes(permission);
}

/** Like `can`, for one item: staff may only change items they are responsible for. */
export function canOnItem(
  role: Role | null,
  userId: string | undefined,
  permission: Permission,
  item: { responsible_user_id: string },
): boolean {
  if (!can(role, permission)) return false;
  return (
    role !== "staff" ||
    permission === "items.read" ||
    permission === "documents.read" ||
    item.responsible_user_id === userId
  );
}

/** Could this member look after items at this location? (`can_look_after` in the API) */
export function canLookAfter(
  member: { role: string; status: string; location_ids: string[] },
  locationId: string,
): boolean {
  if (member.status !== "active" || member.role === "viewer") return false;
  const everywhere = member.role === "owner" || member.role === "admin";
  return everywhere || member.location_ids.includes(locationId);
}

/** Permission each page needs. Drives both the sidebar and the route guards. */
export const PAGE_NEEDS = {
  "/dashboard": "items.read",
  "/items": "items.read",
  "/items/new": "items.write",
  "/calendar": "items.read",
  "/notifications": "items.read",
  "/onboarding": "items.write",
  "/locations": "locations.manage",
  "/team": "users.manage",
  "/import-export": "data.import_export",
  "/audit": "audit.read",
  "/settings": "org.manage",
} as const satisfies Record<string, Permission>;

export type GuardedPath = keyof typeof PAGE_NEEDS;
