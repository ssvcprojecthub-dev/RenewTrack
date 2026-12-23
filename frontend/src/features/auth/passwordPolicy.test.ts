import { describe, expect, it } from "vitest";

import { evaluatePasswordPolicy, passwordMeetsPolicy } from "./passwordPolicy";

describe("passwordMeetsPolicy", () => {
  // Expected values are what the API answers (_check_password_strength, 10 to 128 characters).
  it.each([
    ["Abcdefghi1", true],
    ["passw\u00f6rd-1", true],
    ["password\u00e91x", false], // an accented letter is not a symbol
    ["\u00c9cole-ferm\u00e9e", true],
    ["Ab1-\u{1f600}\u{1f600}\u{1f600}", false], // 7 characters
    ["Ab1-".repeat(32), true],
    ["Ab1-".repeat(32) + "x", false],
  ])("%s: %s", (password, ok) => {
    expect(passwordMeetsPolicy(password)).toBe(ok);
  });

  it("says when a password is too long", () => {
    expect(evaluatePasswordPolicy("Ab1-".repeat(33)).tooLong).toBe(true);
  });
});
