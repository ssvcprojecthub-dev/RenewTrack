/**
 * DEV ONLY: typed sample data shaped exactly like GET /api/v1/items (Page[ItemOut]).
 * Used while the backend endpoints and auth are not implemented. See devSession.ts.
 */
import { addDays, format } from "date-fns";

import type { DevDataset } from "@/features/auth/devSession";

import type { Item, ItemListQuery, ItemPage, ItemStatus } from "./types";

const LOCATION_MAIN = "4b0f6a52-1c3e-4f0a-9a51-0d6f1b8e2a01";
const LOCATION_BRANCH = "4b0f6a52-1c3e-4f0a-9a51-0d6f1b8e2a02";
const CATEGORY = "8c1e2d3f-5a6b-4c7d-8e9f-0a1b2c3d4e01";
const OWNER = "a71d0c4e-2b3a-4d5e-9f60-718293a4b501";

// Mirrors backend/app/domain/status.py with default thresholds 7/30/90.
function statusFor(days: number, archived: boolean): ItemStatus {
  if (archived) return "archived";
  if (days < 0) return "expired";
  if (days <= 7) return "expiring_7";
  if (days <= 30) return "expiring_30";
  if (days <= 90) return "expiring_90";
  return "healthy";
}

const SAMPLE: ReadonlyArray<[title: string, days: number, location: string, archived?: boolean]> = [
  ["Fire Safety Certificate", -12, LOCATION_MAIN],
  ["Pharmacy Licence", -3, LOCATION_BRANCH],
  ["Biomedical Waste Authorisation", 0, LOCATION_MAIN],
  ["Lift Inspection Certificate", 2, LOCATION_BRANCH],
  ["Professional Indemnity Insurance", 6, LOCATION_MAIN],
  ["Trade Licence", 12, LOCATION_MAIN],
  ["X-Ray Equipment Registration", 25, LOCATION_BRANCH],
  ["Pollution Control Consent", 45, LOCATION_MAIN],
  ["Generator Maintenance Contract", 80, LOCATION_BRANCH],
  ["Clinical Establishment Registration", 120, LOCATION_MAIN],
  ["Signage Permit", 200, LOCATION_BRANCH],
  ["Water Quality Certificate", 300, LOCATION_MAIN],
  ["Old Lease Agreement", -40, LOCATION_MAIN, true],
];

function buildItems(): Item[] {
  const today = new Date();
  return SAMPLE.map(([title, days, location, archived = false], i) => ({
    id: `0f9a0000-0000-4000-8000-${String(i + 1).padStart(12, "0")}`,
    title,
    location_id: location,
    category_id: CATEGORY,
    responsible_user_id: OWNER,
    expiry_date: format(addDays(today, days), "yyyy-MM-dd"),
    cycle_type: "yearly",
    status: statusFor(days, archived),
    days_until_expiry: days,
    issuing_authority: null,
    reference_number: null,
    tags: [],
    archived,
  }));
}

/** Applies the same filters and paging as GET /items so screens behave as they will live. */
export async function listFixtureItems(
  dataset: DevDataset,
  query: ItemListQuery = {},
): Promise<ItemPage> {
  await new Promise((resolve) => setTimeout(resolve, 250)); // make loading states visible
  const page = query.page ?? 1;
  const pageSize = query.page_size ?? 25;
  const needle = query.q?.toLowerCase();
  const all = dataset === "empty" ? [] : buildItems();
  const matches = all.filter(
    (item) =>
      (query.status
        ? item.status === query.status
        : !item.archived || query.include_archived === true) &&
      (!query.location_id || item.location_id === query.location_id) &&
      (!query.category_id || item.category_id === query.category_id) &&
      (!query.responsible_user_id || item.responsible_user_id === query.responsible_user_id) &&
      (!needle || item.title.toLowerCase().includes(needle)) &&
      (!query.expiry_from || item.expiry_date >= query.expiry_from) &&
      (!query.expiry_to || item.expiry_date <= query.expiry_to),
  );
  return {
    data: matches.slice((page - 1) * pageSize, page * pageSize),
    meta: { page, page_size: pageSize, total: matches.length },
  };
}
