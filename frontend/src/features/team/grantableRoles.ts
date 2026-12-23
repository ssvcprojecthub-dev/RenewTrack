import type { Role } from "@/features/auth/AuthProvider";

const INVITABLE = ["admin", "manager", "staff", "viewer"] as const;
export type InvitableRole = (typeof INVITABLE)[number];

/** Roles this user may invite: only below their own. The API enforces the same rule. */
export function grantableRoles(role: Role | null): readonly InvitableRole[] {
  if (role === "owner") return INVITABLE;
  return role === "admin" ? INVITABLE.slice(1) : [];
}
