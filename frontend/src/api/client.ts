/**
 * Typed API client. Types in schema.d.ts are generated from the backend's OpenAPI
 * (`npm run gen:api`) so contract drift fails the type-check in CI.
 */
import createClient from "openapi-fetch";

import type { paths } from "./schema";
import { refreshSession } from "./session";

let accessToken: string | null = null; // in memory only — never localStorage (XSS)
export const setAccessToken = (t: string | null) => {
  accessToken = t;
};
export const getAccessToken = () => accessToken;

/** Whose session this is. Only compared: the server is what checks tokens. */
function membership(token: string): unknown {
  try {
    const payload = token.split(".")[1]!.replaceAll("-", "+").replaceAll("_", "/");
    return (JSON.parse(atob(payload)) as { mid?: unknown }).mid;
  } catch {
    return undefined;
  }
}

/** Replace an access token the server refused. False if this session is over. */
async function renew(refused: string): Promise<boolean> {
  if (accessToken === refused) {
    const session = await refreshSession();
    // Meanwhile the user may have signed out, or someone else signed in in another tab.
    if (
      session &&
      accessToken === refused &&
      membership(session.accessToken) === membership(refused)
    ) {
      accessToken = session.accessToken;
    }
  }
  return (
    accessToken !== null &&
    accessToken !== refused &&
    membership(accessToken) === membership(refused)
  );
}

/**
 * Send a request with the access token. Access tokens last 15 minutes, so if this one is
 * refused, get a new one and send the request once more.
 */
export async function authorizedFetch(
  send: (authorization: Record<string, string>) => Promise<Response>,
): Promise<Response> {
  const token = accessToken;
  if (!token) return send({});
  const response = await send({ Authorization: `Bearer ${token}` });
  if (response.status !== 401 || !(await renew(token))) return response;
  return send({ Authorization: `Bearer ${accessToken}` });
}

// Generated paths already start with /api/v1, so the base URL is the site root.
export const api = createClient<paths>({
  baseUrl: "",
  credentials: "include",
  fetch: (request: Request) =>
    authorizedFetch((authorization) => {
      const copy = request.clone(); // a request's body can be sent only once
      for (const [name, value] of Object.entries(authorization)) copy.headers.set(name, value);
      return fetch(copy);
    }),
});

export type ApiError = {
  error: { code: string; message: string; details?: unknown; request_id?: string };
};
