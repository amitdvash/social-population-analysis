// Every date from the API has a time and a timezone, so the day shown is the user's own day.
const dateFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
});
const timeFormat = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" });

const HOUR_MS = 3600_000;

/** 3104552 -> "3,104,552". */
export const formatCount = (count: number) => count.toLocaleString("en-US");

/** "12 Nov 2026". */
export const formatDate = (iso: string) => dateFormat.format(new Date(iso));

function daysBefore(date: Date, now: Date): number {
  const startOfDay = (day: Date) => new Date(day.getFullYear(), day.getMonth(), day.getDate());
  return Math.round((startOfDay(now).getTime() - startOfDay(date).getTime()) / (24 * HOUR_MS));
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
