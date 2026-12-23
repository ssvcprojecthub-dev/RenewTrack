/** The browser's session: an HttpOnly cookie that is exchanged for access tokens (ADR-0006). */
import { toApiRequestError } from "./errors";

const ROLES = ["owner", "admin", "manager", "staff", "viewer"] as const;
export type Role = (typeof ROLES)[number];
export type Session = { accessToken: string; role: Role };

export function parseSession(body: unknown): Session | null {
  if (typeof body !== "object" || body === null) return null;
  const { access_token: accessToken, role } = body as Record<string, unknown>;
  const known = ROLES.find((r) => r === role);
  return typeof accessToken === "string" && known ? { accessToken, role: known } : null;
}

async function requestSession(): Promise<Session | null> {
  const response = await fetch("/api/v1/auth/refresh", {
    method: "POST",
    credentials: "include",
    // Finish even if the page is reloaded: the old cookie is used up, so the new one must arrive.
    keepalive: true,
    signal: AbortSignal.timeout(15_000), // other tabs may be waiting for this one
  });
  if (response.status === 401) return null;
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw toApiRequestError(body, response);
  return parseSession(body);
}

/** Anything that replaces the session cookie runs in here, so that no answer overwrites another. */
export async function oneTabAtATime<T>(run: () => Promise<T>): Promise<T> {
  // Not available on plain-HTTP sites; there, tabs that start together may have to sign in again.
  if (!("locks" in navigator)) return run();
  return await navigator.locks.request("renewtrack-session", run);
}

let inFlight: Promise<Session | null> | null = null;

/**
 * Get a new access token. Null when nobody is signed in; throws when the server can't be reached.
 *
 * Each cookie works once, and using one twice ends the session, because it could be stolen. So
 * only one request may run at a time: callers in this tab share it, and other tabs wait for it.
 */
export function refreshSession(): Promise<Session | null> {
  inFlight ??= oneTabAtATime(requestSession).finally(() => {
    inFlight = null;
  });
  return inFlight;
}

/** End the session on the server, so that the cookie stops working. */
export async function endSession(): Promise<void> {
  // keepalive: also when the tab is closed right away.
  await fetch("/api/v1/auth/logout", {
    method: "POST",
    credentials: "include",
    keepalive: true,
  }).catch(() => undefined);
}
