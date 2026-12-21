/**
 * Typed API client. Types in schema.d.ts are generated from the backend's OpenAPI
 * (`npm run gen:api`) so contract drift fails the type-check in CI.
 */
import createClient, { type Middleware } from "openapi-fetch";

import type { paths } from "./schema";

let accessToken: string | null = null; // in memory only — never localStorage (XSS)
export const setAccessToken = (t: string | null) => {
  accessToken = t;
};
export const getAccessToken = () => accessToken;

const auth: Middleware = {
  async onRequest({ request }) {
    if (accessToken) request.headers.set("Authorization", `Bearer ${accessToken}`);
    return request;
  },
};

// Generated paths already start with /api/v1, so the base URL is the site root.
export const api = createClient<paths>({ baseUrl: "", credentials: "include" });
api.use(auth);

export type ApiError = {
  error: { code: string; message: string; details?: unknown; request_id?: string };
};
