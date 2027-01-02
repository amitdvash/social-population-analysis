import { expect, test } from "vitest";

import {
  formatCount,
  formatDate,
  formatDateTime,
  formatPeriod,
  formatPeriodShort,
  formatSince,
  formatStarted,
  formatUnitPrice,
} from "./format";

// The tests run in America/New_York (vite.config.ts).
const now = new Date("2026-12-05T15:00:00-05:00");

test("formatCount groups thousands", () => {
  expect(formatCount(3104552)).toBe("3,104,552");
});

test("formatUnitPrice keeps a price under a cent", () => {
  expect([0.1, 0.056, 15].map(formatUnitPrice)).toEqual(["$0.10", "$0.056", "$15.00"]);
});

test("formatDate shows the day in the user's timezone", () => {
  expect(formatDate("2026-11-13T04:30:00Z")).toBe("12 Nov 2026");
});

test("formatDateTime shows the day and time in the user's timezone", () => {
  expect(formatDateTime("2026-11-13T04:30:00Z")).toBe("12 Nov 2026, 23:30");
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

test("formats a period in UTC, so the tests' New York time doesn't move it a day back", () => {
  expect(formatPeriod("2020-01-01", "month")).toBe("Jan 2020");
  expect(formatPeriod("2020-01-01", "year")).toBe("2020");
  expect(formatPeriod("2026-12-09", "day")).toBe("9 Dec 2026");
  expect(formatPeriod("2026-12-07", "week")).toBe("Week of 7 Dec 2026");
});

test("an axis label leaves out the year of a day or a week", () => {
  expect(formatPeriodShort("2026-12-09", "day")).toBe("9 Dec");
  expect(formatPeriodShort("2026-12-07", "week")).toBe("7 Dec");
  expect(formatPeriodShort("2026-03-01", "month")).toBe("Mar 2026");
  expect(formatPeriodShort("2026-01-01", "year")).toBe("2026");
});
