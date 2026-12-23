/**
 * DEV ONLY: typed sample data shaped exactly like the items API (ItemOut, Page[ItemOut]).
 * Used while the backend endpoints and auth are not implemented. See devSession.ts.
 */
import { addDays, differenceInCalendarDays, format, parseISO, startOfDay } from "date-fns";

import { ApiRequestError } from "@/api/errors";
import type { DevDataset } from "@/features/auth/devSession";
import { suggestNextExpiry } from "@/lib/recurrence";

import type {
  ItemDetail,
  CycleType,
  Item,
  ItemListQuery,
  ItemPage,
  ItemStatus,
  RenewBody,
  ItemCycle,
} from "./types";

const LOCATION_MAIN = "4b0f6a52-1c3e-4f0a-9a51-0d6f1b8e2a01";
const LOCATION_BRANCH = "4b0f6a52-1c3e-4f0a-9a51-0d6f1b8e2a02";
const CATEGORY = "8c1e2d3f-5a6b-4c7d-8e9f-0a1b2c3d4e01";
const OWNER = "a71d0c4e-2b3a-4d5e-9f60-718293a4b501";
const STAFF = "a71d0c4e-2b3a-4d5e-9f60-718293a4b504";

/** The user a dev fixture session acts as. Staff get their own share of the items. */
export const fixtureUserId = (role: string | null) => (role === "staff" ? STAFF : OWNER);

// Mirrors backend/app/domain/status.py with default thresholds 7/30/90.
function statusFor(days: number, archived: boolean): ItemStatus {
  if (archived) return "archived";
  if (days < 0) return "expired";
  if (days <= 7) return "expiring_7";
  if (days <= 30) return "expiring_30";
  if (days <= 90) return "expiring_90";
  return "healthy";
}

type Sample = {
  title: string;
  days: number;
  location: string;
  cycle?: CycleType;
  authority?: string;
  reference?: string;
  tags?: string[];
  archived?: boolean;
};

const SAMPLE: readonly Sample[] = [
  {
    title: "Fire Safety Certificate",
    days: -12,
    location: LOCATION_MAIN,
    authority: "City Fire Department",
    reference: "FSC/2025/0042",
    tags: ["safety"],
  },
  {
    title: "Pharmacy Licence",
    days: -3,
    location: LOCATION_BRANCH,
    authority: "State Drugs Control",
    reference: "PL-20-118734",
  },
  {
    title: "Biomedical Waste Authorisation",
    days: 0,
    location: LOCATION_MAIN,
    authority: "Pollution Control Board",
  },
  { title: "Lift Inspection Certificate", days: 2, location: LOCATION_BRANCH, cycle: "quarterly" },
  {
    title: "Professional Indemnity Insurance",
    days: 6,
    location: LOCATION_MAIN,
    reference: "POL-9981-PI",
    tags: ["insurance"],
  },
  { title: "Trade Licence", days: 12, location: LOCATION_MAIN, authority: "Municipal Corporation" },
  { title: "X-Ray Equipment Registration", days: 25, location: LOCATION_BRANCH, cycle: "none" },
  { title: "Pollution Control Consent", days: 45, location: LOCATION_MAIN },
  {
    title: "Generator Maintenance Contract",
    days: 80,
    location: LOCATION_BRANCH,
    cycle: "monthly",
  },
  { title: "Clinical Establishment Registration", days: 120, location: LOCATION_MAIN },
  { title: "Signage Permit", days: 200, location: LOCATION_BRANCH },
  { title: "Water Quality Certificate", days: 300, location: LOCATION_MAIN },
  { title: "Old Lease Agreement", days: -40, location: LOCATION_MAIN, archived: true },
];

const fixtureId = (i: number) => `0f9a0000-0000-4000-8000-${String(i + 1).padStart(12, "0")}`;

/** Expiry dates changed by fixture renewals in this browser session, by item id. */
const renewed = new Map<string, string>();
/** Cycles closed by fixture renewals, newest first, by item id. */
const closedCycles = new Map<string, ItemCycle[]>();
/** When an overdue fixture item was acknowledged, by item id and expiry date. */
const acknowledged = new Map<string, string>();
const archivedChanges = new Map<string, boolean>();

export const FIXTURE_NAMES = {
  category: "Licences & permits",
  people: { [OWNER]: "Sample Owner", [STAFF]: "Sample Staff" } as Record<string, string>,
  locations: { [LOCATION_MAIN]: "Main Clinic", [LOCATION_BRANCH]: "East Branch" } as Record<
    string,
    string
  >,
};

export function fixtureFilterOptions() {
  const options = (names: Record<string, string>) =>
    Object.entries(names).map(([id, name]) => ({ id, name }));
  return {
    locations: options(FIXTURE_NAMES.locations),
    categories: [{ id: CATEGORY, name: FIXTURE_NAMES.category }],
    people: options(FIXTURE_NAMES.people),
  };
}

function buildItems(): Item[] {
  const today = startOfDay(new Date());
  return SAMPLE.map((s, i) => {
    const id = fixtureId(i);
    const expiry = renewed.get(id) ?? format(addDays(today, s.days), "yyyy-MM-dd");
    const days = differenceInCalendarDays(parseISO(expiry), today);
    const archived = archivedChanges.get(id) ?? s.archived ?? false;
    return {
      id,
      title: s.title,
      location_id: s.location,
      category_id: CATEGORY,
      responsible_user_id: i % 2 === 0 ? OWNER : STAFF,
      expiry_date: expiry,
      cycle_type: s.cycle ?? "yearly",
      status: statusFor(days, archived),
      days_until_expiry: days,
      issuing_authority: s.authority ?? null,
      reference_number: s.reference ?? null,
      tags: s.tags ?? [],
      archived,
    };
  });
}

const delay = (ms = 250) => new Promise((resolve) => setTimeout(resolve, ms)); // visible loading

/** Applies the same filters and paging as GET /items so screens behave as they will live. */
export async function listFixtureItems(
  dataset: DevDataset,
  query: ItemListQuery = {},
): Promise<ItemPage> {
  await delay();
  const page = query.page ?? 1;
  const pageSize = query.page_size ?? 25;
  const words = (query.q ?? "").toLowerCase().split(/\s+/).filter(Boolean);
  const text = (item: Item) =>
    [item.title, item.reference_number, item.issuing_authority].join("\n").toLowerCase();
  const all = dataset === "empty" ? [] : buildItems();
  const matches = all.filter(
    (item) =>
      (query.status
        ? item.status === query.status
        : !item.archived || query.include_archived === true) &&
      (!query.location_id || item.location_id === query.location_id) &&
      (!query.category_id || item.category_id === query.category_id) &&
      (!query.responsible_user_id || item.responsible_user_id === query.responsible_user_id) &&
      words.every((word) => text(item).includes(word)) &&
      (!query.expiry_from || item.expiry_date >= query.expiry_from) &&
      (!query.expiry_to || item.expiry_date <= query.expiry_to),
  );
  const sort = query.sort ?? "expiry_date";
  const key = (item: Item) => (sort.endsWith("title") ? item.title : item.expiry_date);
  matches.sort((a, b) => key(a).localeCompare(key(b)) * (sort.startsWith("-") ? -1 : 1));
  if (!sort.endsWith("title")) matches.sort((a, b) => Number(a.archived) - Number(b.archived));
  return {
    data: matches.slice((page - 1) * pageSize, page * pageSize),
    meta: { page, page_size: pageSize, total: matches.length },
  };
}

function notFound(): ApiRequestError {
  return new ApiRequestError("Item not found", 404, "NOT_FOUND", "dev-fixture");
}

/** GET /items/{id}. */
export async function getFixtureItem(dataset: DevDataset, id: string): Promise<ItemDetail> {
  await delay();
  const item = dataset === "empty" ? undefined : buildItems().find((i) => i.id === id);
  if (!item) throw notFound();
  return {
    ...item,
    suggested_next_expiry: suggestNextExpiry(item.expiry_date, item.cycle_type),
    acknowledged_at: acknowledged.get(id + item.expiry_date),
    acknowledged_by_name: acknowledged.has(id + item.expiry_date) ? "Sample User" : null,
  };
}

/** POST /items/{id}/renew: same validation as the API (05-domain-rules §3, RenewRequest). */
export async function renewFixtureItem(
  dataset: DevDataset,
  id: string,
  body: RenewBody,
): Promise<Item> {
  await delay(400);
  const item = dataset === "empty" ? undefined : buildItems().find((i) => i.id === id);
  if (!item) throw notFound();
  if (
    body.new_expiry_date === item.expiry_date ||
    (body.new_expiry_date < item.expiry_date && !body.confirm_earlier_date)
  ) {
    throw new ApiRequestError(
      "The new expiry date must be after the current expiry date.",
      422,
      "VALIDATION_ERROR",
      "dev-fixture",
    );
  }
  const now = new Date().toISOString();
  closedCycles.set(id, [
    {
      id: `${id}-${item.expiry_date}`,
      expiry_date: item.expiry_date,
      is_current: false,
      renewed_at: now,
      created_at: now,
    },
    ...(closedCycles.get(id) ?? []),
  ]);
  renewed.set(id, body.new_expiry_date);
  return buildItems().find((i) => i.id === id)!;
}

/** GET /items/{id}/history. */
export async function getFixtureHistory(dataset: DevDataset, id: string): Promise<ItemCycle[]> {
  const item = await getFixtureItem(dataset, id);
  const current: ItemCycle = {
    id: `${id}-${item.expiry_date}`,
    expiry_date: item.expiry_date,
    is_current: true,
    created_at: new Date().toISOString(),
  };
  return [current, ...(closedCycles.get(id) ?? [])];
}

/** POST /items/{id}/archive and /unarchive. */
export async function archiveFixtureItem(
  dataset: DevDataset,
  id: string,
  archived: boolean,
): Promise<void> {
  await getFixtureItem(dataset, id);
  archivedChanges.set(id, archived);
}

/** POST /items/{id}/acknowledge. */
export async function acknowledgeFixtureItem(dataset: DevDataset, id: string): Promise<void> {
  const item = await getFixtureItem(dataset, id);
  acknowledged.set(id + item.expiry_date, new Date().toISOString());
}
