import { apiRequest, type AuditEntry } from "@/api/workspace";
import type { DevDataset } from "@/features/auth/devSession";

/** Latest entries from GET /api/v1/audit (owners and admins only). */
export async function fetchActivity(dataset: DevDataset | null): Promise<AuditEntry[]> {
  if (dataset) return [];
  const page = await apiRequest<{ data: AuditEntry[] }>("/api/v1/audit?page_size=5");
  return page.data;
}
