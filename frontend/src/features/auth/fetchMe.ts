import { api } from "@/api/client";
import { toApiRequestError } from "@/api/errors";
import type { components } from "@/api/schema";
import { fixtureUserId } from "@/features/items/fixtures";

import type { Role } from "./AuthProvider";
import type { DevDataset } from "./devSession";

export type Me = Pick<
  components["schemas"]["MeOut"],
  "user_id" | "name" | "organization_name" | "role" | "location_ids"
>;

/** GET /api/v1/org/me */
export async function fetchMe(dataset: DevDataset | null, role: Role | null): Promise<Me> {
  if (dataset) {
    return {
      user_id: fixtureUserId(role),
      name: "Sample User",
      organization_name: "Sample Clinic",
      role: role ?? "viewer",
      location_ids: ["sample"],
    };
  }
  const { data, error, response } = await api.GET("/api/v1/org/me");
  if (error !== undefined || !data) throw toApiRequestError(error, response);
  return data;
}
