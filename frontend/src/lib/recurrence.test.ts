import { afterEach, describe, expect, it, vi } from "vitest";

import type { CycleType } from "@/features/items/types";

import { addMonthsSticky, suggestNextExpiry } from "./recurrence";

// Cases from docs/architecture/05-domain-rules-and-reminder-engine.md §2.
describe("addMonthsSticky", () => {
  it.each([
    ["2027-01-31", 1, "2027-02-28"], // clamp
    ["2027-02-28", 1, "2027-03-31"], // month-end stays month-end
    ["2028-02-29", 12, "2029-02-28"], // leap-year clamp
    ["2027-01-15", 1, "2027-02-15"], // normal
    ["2026-11-30", 3, "2027-02-28"], // month-end across a year
    ["2026-12-15", 1, "2027-01-15"], // year rollover
  ])("%s + %i months = %s", (from, months, expected) => {
    expect(addMonthsSticky(from, months)).toBe(expected);
  });
});

describe("suggestNextExpiry", () => {
  it("adds the cycle length", () => {
    expect(suggestNextExpiry("2027-03-31", "yearly")).toBe("2028-03-31");
    expect(suggestNextExpiry("2027-03-31", "quarterly")).toBe("2027-06-30");
    expect(suggestNextExpiry("2027-03-15", "monthly")).toBe("2027-04-15");
    expect(suggestNextExpiry("2027-03-15", "custom", 45)).toBe("2027-04-29");
  });

  it("returns null when the user must enter the date", () => {
    expect(suggestNextExpiry("2027-03-15", "none")).toBeNull();
    expect(suggestNextExpiry("2027-03-15", "custom")).toBeNull();
  });
});

// RT-199. The same list is in backend/tests/unit/domain/test_recurrence.py: change both.
const EDGE_CASES: [string, CycleType, number | null, string | null][] = [
  ["2027-01-31", "monthly", null, "2027-02-28"],
  ["2028-01-31", "monthly", null, "2028-02-29"],
  ["2027-01-30", "monthly", null, "2027-02-28"],
  ["2028-01-30", "monthly", null, "2028-02-29"],
  ["2027-02-28", "monthly", null, "2027-03-31"],
  ["2028-02-28", "monthly", null, "2028-03-28"],
  ["2028-02-29", "monthly", null, "2028-03-31"],
  ["2027-03-30", "monthly", null, "2027-04-30"],
  ["2027-12-31", "monthly", null, "2028-01-31"],
  ["2026-11-30", "quarterly", null, "2027-02-28"],
  ["2027-11-30", "quarterly", null, "2028-02-29"],
  ["2027-11-29", "quarterly", null, "2028-02-29"],
  ["2027-08-31", "quarterly", null, "2027-11-30"],
  ["2028-02-29", "yearly", null, "2029-02-28"],
  ["2027-02-28", "yearly", null, "2028-02-29"],
  ["2028-02-28", "yearly", null, "2029-02-28"],
  ["2099-02-28", "yearly", null, "2100-02-28"],
  ["2028-02-28", "custom", 1, "2028-02-29"],
  ["2027-02-28", "custom", 1, "2027-03-01"],
  ["2027-03-27", "custom", 1, "2027-03-28"],
  ["2027-10-30", "custom", 2, "2027-11-01"],
  ["2027-03-31", "custom", 365, "2028-03-30"],
  ["2027-01-01", "custom", 3650, "2036-12-29"],
  ["9999-12-01", "monthly", null, null],
  ["9999-12-31", "custom", 1, null],
  ["2027-03-31", "none", null, null],
];

// Places where a day can have 23 or 25 hours, or start at 1:00, and both ends of the date line.
const ZONES = [
  "UTC",
  "America/New_York",
  "Europe/London",
  "Africa/Cairo",
  "Asia/Kolkata",
  "Pacific/Kiritimati",
  "Pacific/Pago_Pago",
];

describe.each(ZONES)("date edge cases in %s", (zone) => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("gives the same dates as the API", () => {
    vi.stubEnv("TZ", zone);
    for (const [previous, cycle, days, expected] of EDGE_CASES) {
      expect([previous, cycle, suggestNextExpiry(previous, cycle, days)]).toEqual([
        previous,
        cycle,
        expected,
      ]);
    }
  });
});

it("really changes the time zone in the cases above", () => {
  vi.stubEnv("TZ", "Pacific/Kiritimati");
  expect(new Date(2027, 0, 1).getTimezoneOffset()).toBe(-14 * 60);
  vi.unstubAllEnvs();
});

it.each(["", "2027-1", "2027-02-30", "12027-01-01"])("suggests nothing for %j", (text) => {
  expect(suggestNextExpiry(text, "yearly")).toBeNull();
});
