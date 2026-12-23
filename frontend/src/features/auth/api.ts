import { ApiRequestError, toApiRequestError } from "@/api/errors";
import { authorizedFetch } from "@/api/client";
import { oneTabAtATime, parseSession, type Session } from "@/api/session";
import { apiRequest } from "@/api/workspace";

export type LoginCredentials = {
  email: string;
  password: string;
};

export type RegisterPayload = {
  organization_name: string;
  name: string;
  email: string;
  password: string;
  timezone?: string;
};

/**
 * Turn an API error into a clear, user-safe message.
 * Credential failures stay intentionally generic (docs/architecture/04-security-architecture.md).
 */
export function authErrorMessage(error: unknown): {
  message: string;
  code?: string;
  requestId?: string;
  unavailable?: boolean;
} {
  if (error instanceof ApiRequestError) {
    if (error.status === 501) {
      return {
        message:
          "Email sign-in is not yet enabled on the server (US-02). Please check back once the auth API is live.",
        code: error.code,
        requestId: error.requestId,
        unavailable: true,
      };
    }
    switch (error.code) {
      case "AUTH_INVALID_CREDENTIALS":
        return {
          message: error.message.toLowerCase().includes("current password")
            ? "Current password is incorrect. Please check and try again."
            : "Incorrect email or password. Please try again.",
          code: error.code,
          requestId: error.requestId,
        };
      case "AUTH_ACCOUNT_LOCKED":
        return {
          message:
            "This account is temporarily locked after too many failed attempts. Please wait 15 minutes or reset your password.",
          code: error.code,
          requestId: error.requestId,
        };
      case "AUTH_EMAIL_NOT_VERIFIED":
        return {
          message: "Please verify your email address before signing in.",
          code: error.code,
          requestId: error.requestId,
        };
      case "AUTH_TOKEN_EXPIRED":
        return {
          message:
            error.message || "This link is invalid or has expired. Request a new link to continue.",
          code: error.code,
          requestId: error.requestId,
        };
      case "RATE_LIMITED":
        return {
          message: error.message || "Too many attempts. Please wait a moment and try again.",
          code: error.code,
          requestId: error.requestId,
        };
      case "CONFLICT_DUPLICATE_EMAIL":
        return {
          message: "An account with this email already exists. Try signing in instead.",
          code: error.code,
          requestId: error.requestId,
        };
      default:
        return {
          message: error.message || "Unable to complete your request right now. Please try again.",
          code: error.code,
          requestId: error.requestId,
        };
    }
  }
  if (error instanceof TypeError) {
    return {
      message: "Could not reach the server. Check your connection and try again.",
    };
  }
  return {
    message: error instanceof Error ? error.message : "Something went wrong. Please try again.",
  };
}

/**
 * POST /api/v1/auth/register.
 * Creates the organization and its owner. There is no session until the emailed link is used.
 */
export function registerUser(payload: RegisterPayload): Promise<{ email: string }> {
  return apiRequest<{ email: string }>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify({
      organization_name: payload.organization_name.trim(),
      name: payload.name.trim(),
      email: payload.email.trim(),
      password: payload.password,
      timezone: payload.timezone ?? (Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"),
    }),
  });
}

/** POST /api/v1/auth/verify-email */
export function verifyEmail(token: string): Promise<void> {
  return apiRequest<void>("/api/v1/auth/verify-email", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

/** POST /api/v1/auth/verify-email/resend. The answer never says whether the account exists. */
export function resendVerification(email: string): Promise<void> {
  return apiRequest<void>("/api/v1/auth/verify-email/resend", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

/**
 * POST /api/v1/auth/login.
 * Refresh tokens travel via HttpOnly cookie (`credentials: "include"`); access tokens stay in
 * memory only.
 */
export async function loginUser(credentials: LoginCredentials): Promise<Session> {
  const response = await fetch("/api/v1/auth/login", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: credentials.email.trim(),
      password: credentials.password,
    }),
  });

  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw toApiRequestError(body, response);
  }

  const parsed = parseSession(body);
  if (!parsed) {
    throw new ApiRequestError(
      "Unexpected response from the sign-in service.",
      response.status,
      "UNKNOWN",
      response.headers.get("x-request-id") ?? undefined,
    );
  }
  return parsed;
}

/**
 * POST /api/v1/auth/password-reset/request.
 * Server always responds neutrally so account existence is never leaked.
 */
export async function requestPasswordReset(email: string): Promise<void> {
  const response = await fetch("/api/v1/auth/password-reset/request", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: email.trim() }),
  });

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    throw toApiRequestError(body, response);
  }
}

/** POST /api/v1/auth/password-reset/confirm */
export function confirmPasswordReset(payload: {
  token: string;
  new_password: string;
}): Promise<void> {
  return apiRequest<void>("/api/v1/auth/password-reset/confirm", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** POST /api/v1/auth/password/change: verifies current DB password and rotates session tokens. */
export async function changePassword(payload: {
  current_password: string;
  new_password: string;
}): Promise<Session> {
  // The answer replaces the session cookie, as a refresh does. Only the request itself holds the
  // lock: if the access token has expired, authorizedFetch refreshes it, which needs the lock too.
  const response = await authorizedFetch((authorization) =>
    oneTabAtATime(() =>
      fetch("/api/v1/auth/password/change", {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json", ...authorization },
        body: JSON.stringify(payload),
        keepalive: true, // the new cookie must arrive even if the page is closed
        signal: AbortSignal.timeout(15_000), // other tabs may be waiting for this one
      }),
    ),
  );
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) throw toApiRequestError(body, response);
  const parsed = parseSession(body);
  if (!parsed) throw new Error("Unexpected response from the server. Try signing in again.");
  return parsed;
}

export type InvitePreview = { organization_name: string; email: string; role: string };

/** POST /api/v1/auth/invites/preview: who the invitation is from and for. */
export function previewInvite(token: string): Promise<InvitePreview> {
  return apiRequest<InvitePreview>("/api/v1/auth/invites/preview", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

/** POST /api/v1/auth/invites/accept: creates the account and signs in. */
export async function acceptInvite(payload: {
  token: string;
  name: string;
  password: string;
}): Promise<Session> {
  const body = await apiRequest<unknown>("/api/v1/auth/invites/accept", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  const parsed = parseSession(body);
  if (!parsed) throw new Error("Unexpected response from the server. Try signing in.");
  return parsed;
}
