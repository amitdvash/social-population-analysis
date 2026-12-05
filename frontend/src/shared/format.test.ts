import { expect, test } from "vitest";

import { formatCount, formatDate, formatSince, formatStarted } from "./format";

// The tests run in America/New_York (vite.config.ts).
const now = new Date("2026-12-05T15:00:00-05:00");

test("formatCount groups thousands", () => {
  expect(formatCount(3104552)).toBe("3,104,552");
});

test("formatDate shows the day in the user's timezone", () => {
  expect(formatDate("2026-11-13T04:30:00Z")).toBe("12 Nov 2026");
});

test("formatSince says hours today, Yesterday, then the date", () => {
  expect(formatSince("2026-12-05T14:40:00-05:00", now)).toBe("Just now");
  expect(formatSince("2026-12-05T13:00:00-05:00", now)).toBe("2 hours ago");
  expect(formatSince("2026-12-04T09:00:00-05:00", now)).toBe("Yesterday");
  expect(formatSince("2026-11-28T09:00:00-05:00", now)).toBe("28 Nov 2026");
});

test("formatStarted gives the time for today", () => {
  expect(formatStarted("2026-12-05T09:12:00-05:00", now)).toBe("Today 09:12");
  expect(formatStarted("2026-12-04T09:12:00-05:00", now)).toBe("Yesterday");
  expect(formatStarted("2026-12-01T09:12:00-05:00", now)).toBe("1 Dec 2026");
});
