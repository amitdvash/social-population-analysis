import type { components } from "../api/schema";

// Every date from the API has a time and a timezone, so the day shown is the user's own day.
const dateFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
});
const dateTimeFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});
const timeFormat = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" });

const usdFormat = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

const unitPriceFormat = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 3,
});

const HOUR_MS = 3600_000;

type Resolution = components["schemas"]["Resolution"];

// A period starts at 00:00 UTC on its first day, so it is formatted in UTC: in New York the
// 1st of a month would otherwise show as the month before.
const utcFormat = (options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat("en-GB", { ...options, timeZone: "UTC" });
const utcDay = utcFormat({ day: "numeric", month: "short", year: "numeric" });
const utcMonth = utcFormat({ month: "short", year: "numeric" });
const utcYear = utcFormat({ year: "numeric" });
const utcDayOfYear = utcFormat({ day: "numeric", month: "short" });

/** 3104552 -> "3,104,552". */
export const formatCount = (count: number) => count.toLocaleString("en-US");

/** 17.5 -> "$17.50". */
export const formatUsd = (amount: number) => usdFormat.format(amount);

/** A price that may be under a cent: 0.1 -> "$0.10", 0.056 -> "$0.056". */
export const formatUnitPrice = (amount: number) => unitPriceFormat.format(amount);

/** "12 Nov 2026". */
export const formatDate = (iso: string) => dateFormat.format(new Date(iso));

function daysBefore(date: Date, now: Date): number {
  const startOfDay = (day: Date) => new Date(day.getFullYear(), day.getMonth(), day.getDate());
  return Math.round((startOfDay(now).getTime() - startOfDay(date).getTime()) / (24 * HOUR_MS));
}

/** "12 Nov 2026, 09:12". */
export const formatDateTime = (iso: string) => dateTimeFormat.format(new Date(iso));

/** A time close to now, inside a sentence: "14:05", "yesterday 22:10", "tomorrow 02:00". */
export function formatMoment(iso: string, now = new Date()): string {
  const days = daysBefore(new Date(iso), now);
  const time = timeFormat.format(new Date(iso));
  if (days === 0) return time;
  if (days === 1) return `yesterday ${time}`;
  return days === -1 ? `tomorrow ${time}` : formatDateTime(iso);
}

/** How long ago, as the lists say it: "2 hours ago", "Yesterday", or the date. */
export function formatSince(iso: string, now = new Date()): string {
  const date = new Date(iso);
  const hours = Math.floor((now.getTime() - date.getTime()) / HOUR_MS);
  const days = daysBefore(date, now);
  if (days === 0) {
    if (hours < 1) return "Just now";
    return hours === 1 ? "1 hour ago" : `${hours} hours ago`;
  }
  return days === 1 ? "Yesterday" : formatDate(iso);
}

/** When something started: "Today 09:12", "Yesterday", or the date. */
export function formatStarted(iso: string, now = new Date()): string {
  const days = daysBefore(new Date(iso), now);
  if (days === 0) return `Today ${timeFormat.format(new Date(iso))}`;
  return days === 1 ? "Yesterday" : formatDate(iso);
}

/** A period by its first day: "9 Dec 2026", "Week of 7 Dec 2026", "Mar 2026" or "2026". */
export function formatPeriod(start: string, period: Resolution): string {
  const date = new Date(start);
  if (period === "day") return utcDay.format(date);
  if (period === "week") return `Week of ${utcDay.format(date)}`;
  return (period === "month" ? utcMonth : utcYear).format(date);
}

/** A period as an axis labels it, without the year of a day or week: "9 Dec", "Mar 2026". */
export function formatPeriodShort(start: string, period: Resolution): string {
  return period === "day" || period === "week"
    ? utcDayOfYear.format(new Date(start))
    : formatPeriod(start, period);
}
