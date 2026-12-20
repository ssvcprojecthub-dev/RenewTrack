import { api } from "@/api/client";
import { toApiRequestError } from "@/api/errors";
import type { DevDataset } from "@/features/auth/devSession";

import { listFixtureItems } from "./fixtures";
import type { DashboardSummary, StatusCountsMap } from "./types";

/** GET /api/v1/dashboard/summary. In a dev fixture session, aggregated from fixtures. */
export async function fetchDashboardSummary(
  locationId: string | undefined,
  dataset: DevDataset | null,
): Promise<DashboardSummary> {
  if (dataset) {
    const page = await listFixtureItems(dataset, {
      page_size: 100,
      include_archived: true,
      location_id: locationId,
    });
    const totals: StatusCountsMap = {
      expired: 0,
      expiring_7: 0,
      expiring_30: 0,
      expiring_90: 0,
      healthy: 0,
      archived: 0,
    };
    const byLocation = new Map<string, StatusCountsMap>();
    for (const item of page.data) {
      totals[item.status] += 1;
      const locCounts = byLocation.get(item.location_id) ?? {
        expired: 0,
        expiring_7: 0,
        expiring_30: 0,
        expiring_90: 0,
        healthy: 0,
        archived: 0,
      };
      locCounts[item.status] += 1;
      byLocation.set(item.location_id, locCounts);
    }
    const locations = Array.from(byLocation.entries()).map(([id, counts], idx) => ({
      location_id: id,
      location_name: `Location ${idx + 1}`,
      timezone: "UTC",
      counts,
      total_active:
        counts.expired +
        counts.expiring_7 +
        counts.expiring_30 +
        counts.expiring_90 +
        counts.healthy,
    }));
    return {
      totals,
      total_active:
        totals.expired +
        totals.expiring_7 +
        totals.expiring_30 +
        totals.expiring_90 +
        totals.healthy,
      thresholds: { expiring_7: 7, expiring_30: 30, expiring_90: 90 },
      locations,
    };
  }

  const { data, error, response } = await api.GET("/api/v1/dashboard/summary", {
    params: { query: locationId ? { location_id: locationId } : undefined },
  });
  if (error !== undefined || !data) throw toApiRequestError(error, response);
  return data;
}
