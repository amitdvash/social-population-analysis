import { formatPeriod } from "./format";

/** The UTC days of the first and last post, YYYY-MM-DD. */
export type PostDays = { first: string; last: string };

const formatDay = (date: string) => formatPeriod(date, "day");

/** Whether `text` is a real day written YYYY-MM-DD, e.g. not 2026-02-30 or an unfinished date. */
function isIsoDay(text: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
  const day = new Date(`${text}T00:00:00Z`);
  return !Number.isNaN(day.getTime()) && day.toISOString().slice(0, 10) === text;
}

/** What is wrong with each date field, if anything: its form, the posts' days, or the order. */
export function dateErrors(
  from: string,
  to: string,
  days: PostDays,
): { from?: string; to?: string } {
  const errorOf = (text: string) => {
    if (!isIsoDay(text)) return "Enter a date as DD MMM YYYY, e.g. 01 Mar 2026.";
    if (text < days.first || text > days.last) {
      return `Choose a date from ${formatDay(days.first)} to ${formatDay(days.last)}.`;
    }
    return undefined;
  };
  const errors = { from: errorOf(from), to: errorOf(to) };
  if (!errors.from && !errors.to && to < from) errors.to = "Choose a date on or after From.";
  return errors;
}
