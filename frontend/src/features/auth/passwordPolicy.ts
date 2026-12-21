/** Same rule as the API: 10+ characters from at least 3 character classes. */
export function passwordMeetsPolicy(password: string): boolean {
  if (password.length < 10) return false;
  const classes = [
    /[a-z]/.test(password),
    /[A-Z]/.test(password),
    /\d/.test(password),
    /[^A-Za-z0-9]/.test(password),
  ].filter(Boolean).length;
  return classes >= 3;
}
