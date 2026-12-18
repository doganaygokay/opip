import { locale, t } from "../i18n";

const number = (digits: number) => new Intl.NumberFormat(locale, { maximumFractionDigits: digits });
const whole = number(0);
const oneDecimal = number(1);
const twoDecimals = number(2);
const dateTime = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" });

const dateOnly = new Intl.DateTimeFormat(locale, { dateStyle: "medium" });

const GIB = 1024 ** 3;

export const formatCount = (value: number) => whole.format(value);
export const formatCores = (value: number) => oneDecimal.format(value);
/** Turkish writes the sign first. */
const percent = (value: string) => (locale === "tr-TR" ? `%${value}` : `${value}%`);
export const formatPercent = (value: number) => percent(oneDecimal.format(value));
export const formatWholePercent = (value: number) => percent(whole.format(value));

const ratio = new Intl.NumberFormat(locale, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
export const formatRatio = (value: number) => ratio.format(value);

/** Coverage is rounded down, so that 99.999% is not shown as complete. */
export const formatCoverage = (value: number) =>
  percent(twoDecimals.format(Math.floor(value * 100) / 100));

export function formatBytes(bytes: number): string {
  if (bytes >= 1024 * GIB)
    return t("{bytes} TiB", { bytes: twoDecimals.format(bytes / (1024 * GIB)) });
  if (bytes >= GIB) return t("{bytes} GiB", { bytes: oneDecimal.format(bytes / GIB) });
  if (bytes >= 1024 ** 2) return t("{bytes} MiB", { bytes: oneDecimal.format(bytes / 1024 ** 2) });
  return t("{bytes} KiB", { bytes: oneDecimal.format(bytes / 1024) });
}

/** Date and time in the time zone of the browser. */
export const formatTime = (iso: string) => dateTime.format(new Date(iso));

export const formatDate = (iso: string) => dateOnly.format(new Date(iso));

export function formatInterval(seconds: number): string {
  if (seconds % 3600 === 0) return t("{seconds} h", { seconds: String(seconds / 3600) });
  return seconds % 60 === 0
    ? t("{seconds} min", { seconds: String(seconds / 60) })
    : t("{seconds} s", { seconds: String(seconds) });
}
