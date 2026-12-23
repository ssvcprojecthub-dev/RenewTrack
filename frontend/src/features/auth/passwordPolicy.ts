export type PasswordPolicyStatus = {
  minLength: boolean;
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
  const minLength = password.length >= 10;
  const hasLower = /[a-z]/.test(password);
  const hasUpper = /[A-Z]/.test(password);
  const hasDigit = /\d/.test(password);
  const hasSymbol = /[^A-Za-z0-9]/.test(password);
  const classCount = [hasLower, hasUpper, hasDigit, hasSymbol].filter(Boolean).length;
  const meetsClasses = classCount >= 3;
  const trimmedEmail = email?.trim().toLowerCase();
  const differsFromEmail = !trimmedEmail || !password || password.toLowerCase() !== trimmedEmail;

  return {
    minLength,
    hasLower,
    hasUpper,
    hasDigit,
    hasSymbol,
    classCount,
    meetsClasses,
    differsFromEmail,
    meetsPolicy: minLength && meetsClasses && differsFromEmail,
  };
}

/** Same rule as the API: 10+ characters from at least 3 character classes. */
export function passwordMeetsPolicy(password: string): boolean {
  const { minLength, meetsClasses } = evaluatePasswordPolicy(password);
  return minLength && meetsClasses;
}
