/** For register(): an empty number input means "not given" instead of NaN. */
export function emptyAsNull(value: unknown): number | null {
  return value === "" || value === null || value === undefined ? null : Number(value);
}

/** Number() that also takes a decimal comma. */
export const parseNumber = (text: string) =>
  Number(text.trim().replace(/^([+-]?\d*),(\d+)$/, "$1.$2"));

export const TIMEZONES = [...new Set(["UTC", ...Intl.supportedValuesOf("timeZone")])];
