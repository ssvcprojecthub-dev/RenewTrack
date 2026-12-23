/** Old names browsers still report, as the API stores them (backend/app/core/clock.py). */
const RENAMED: Record<string, string> = {
  "Asia/Calcutta": "Asia/Kolkata",
  "Asia/Katmandu": "Asia/Kathmandu",
  "Asia/Saigon": "Asia/Ho_Chi_Minh",
  "Asia/Rangoon": "Asia/Yangon",
  "Europe/Kiev": "Europe/Kyiv",
  "America/Buenos_Aires": "America/Argentina/Buenos_Aires",
  "America/Indianapolis": "America/Indiana/Indianapolis",
  "Africa/Asmera": "Africa/Asmara",
  "America/Catamarca": "America/Argentina/Catamarca",
  "America/Cordoba": "America/Argentina/Cordoba",
  "America/Godthab": "America/Nuuk",
  "America/Jujuy": "America/Argentina/Jujuy",
  "America/Louisville": "America/Kentucky/Louisville",
  "America/Mendoza": "America/Argentina/Mendoza",
  "Atlantic/Faeroe": "Atlantic/Faroe",
  "Pacific/Enderbury": "Pacific/Kanton",
  "Pacific/Ponape": "Pacific/Pohnpei",
  "Pacific/Truk": "Pacific/Chuuk",
};

const current = (tz: string) => RENAMED[tz] ?? tz;

export function browserTimezone(): string {
  return current(Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
}

export type TimezoneGroup = { region: string; zones: { value: string; label: string }[] };

/** Every time zone the browser knows, by region. `include` is listed even if it is unknown. */
export function timezoneGroups(include: string): TimezoneGroup[] {
  const names = new Set([
    ...Intl.supportedValuesOf("timeZone").map(current),
    browserTimezone(),
    include,
  ]);
  names.delete("UTC");
  const groups = new Map<string, TimezoneGroup["zones"]>();
  for (const value of [...names].sort()) {
    const [region = value, ...city] = value.split("/");
    const label = (city.join(" – ") || region).replaceAll("_", " ");
    groups.set(region, [...(groups.get(region) ?? []), { value, label }]);
  }
  return [
    { region: "Universal", zones: [{ value: "UTC", label: "UTC" }] },
    ...[...groups].map(([region, zones]) => ({ region, zones })),
  ];
}
