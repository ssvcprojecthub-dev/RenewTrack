export type PasswordPolicyStatus = {
  minLength: boolean;
  tooLong: boolean;
  hasLower: boolean;
  hasUpper: boolean;
  hasDigit: boolean;
  hasSymbol: boolean;
  classCount: number;
  meetsClasses: boolean;
  differsFromEmail: boolean;
  meetsPolicy: boolean;
};

/** Inspect each password rule so forms can show clear live feedback alongside validation. */
export function evaluatePasswordPolicy(password: string, email?: string): PasswordPolicyStatus {
  // As the server counts: whole characters, and letters of any alphabet are letters, not symbols.
  const length = [...password].length;
  const minLength = length >= 10;
  const tooLong = length > 128;
  const hasLower = /\p{Lowercase}/u.test(password);
  const hasUpper = /\p{Uppercase}/u.test(password);
  const hasDigit = /\p{Nd}/u.test(password);
  const hasSymbol = /[^\p{L}\p{N}]/u.test(password);
  const classCount = [hasLower, hasUpper, hasDigit, hasSymbol].filter(Boolean).length;
  const meetsClasses = classCount >= 3;
  const trimmedEmail = email?.trim().toLowerCase();
  const differsFromEmail = !trimmedEmail || !password || password.toLowerCase() !== trimmedEmail;

  return {
    minLength,
    tooLong,
    hasLower,
    hasUpper,
    hasDigit,
    hasSymbol,
    classCount,
    meetsClasses,
    differsFromEmail,
    meetsPolicy: minLength && !tooLong && meetsClasses && differsFromEmail,
  };
}

/** Same rule as the API: 10 to 128 characters from at least 3 character classes. */
export function passwordMeetsPolicy(password: string): boolean {
  return evaluatePasswordPolicy(password).meetsPolicy;
}
