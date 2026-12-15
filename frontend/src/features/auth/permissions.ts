import type { Role } from "./AuthProvider";

/**
 * Client-side copy of backend/app/domain/permissions.py, used ONLY to hide controls.
 * The API enforces the real matrix on every request.
 */
export type Permission = "items.read" | "items.write" | "items.renew";

const GRANTS: Record<Role, readonly Permission[]> = {
  owner: ["items.read", "items.write", "items.renew"],
  admin: ["items.read", "items.write", "items.renew"],
  manager: ["items.read", "items.write", "items.renew"],
  staff: ["items.read", "items.write", "items.renew"], // scoped to own items on the server
  viewer: ["items.read"],
};

export function can(role: Role | null, permission: Permission): boolean {
  return role !== null && GRANTS[role].includes(permission);
}
