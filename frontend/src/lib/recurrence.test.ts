import { describe, expect, it } from "vitest";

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
