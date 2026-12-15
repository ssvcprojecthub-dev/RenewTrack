/**
 * DEV ONLY: a fake session so screens can be built before auth (US-02) and the backend
 * endpoints exist. Data hooks serve typed fixtures while one of these tokens is in use.
 * Every use is guarded by import.meta.env.DEV, so production builds drop it.
 */
export const DEV_TOKEN = "dev-fixtures";
export const DEV_TOKEN_EMPTY = "dev-fixtures-empty";

export type DevDataset = "sample" | "empty";

export function devDataset(token: string | null): DevDataset | null {
  if (!import.meta.env.DEV) return null;
  if (token === DEV_TOKEN) return "sample";
  if (token === DEV_TOKEN_EMPTY) return "empty";
  return null;
}
