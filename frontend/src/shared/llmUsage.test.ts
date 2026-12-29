import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { describeLeftShort, describeQuota, describeUnknown, type LlmUsage } from "./llmUsage";

type Quota = LlmUsage["quotas"][number];

// Local times, so the tests pass in every time zone.
const at = (day: number, hours: number, minutes = 0) =>
  new Date(2026, 11, day, hours, minutes).toISOString();

const requests: Quota = {
  models: ["m"],
  unit: "daily_requests",
  limit: 1000,
  remaining: 988,
  resets_at: at(29, 2),
  read_at: null,
};
const budget: Quota = { ...requests, unit: "usd", limit: 50, remaining: 17.5, resets_at: null };

beforeEach(() => {
  vi.useFakeTimers({ now: new Date(2026, 11, 28, 14, 30) });
});
afterEach(() => {
  vi.useRealTimers();
});

test("a number read now is today's, with the user's own time of the reset", () => {
  expect(describeLeftShort(requests)).toBe("988 of 1,000 left today");
  expect(describeQuota(requests)).toBe(
    "988 of 1,000 requests left today, back to 1,000 by tomorrow 02:00",
  );
  expect(describeLeftShort({ ...requests, remaining: 0 })).toBe("none left today");
  expect(describeQuota({ ...requests, remaining: 1000 })).toBe(
    "1,000 of 1,000 requests left today",
  );
});

test("a number from an earlier reply says when it was read", () => {
  const earlier = { ...requests, read_at: at(28, 14, 5), resets_at: at(28, 18) };
  expect(describeLeftShort(earlier)).toBe("988 of 1,000 left as of 14:05");
  expect(describeQuota(earlier)).toBe(
    "988 of 1,000 requests left as of 14:05, back to 1,000 by 18:00",
  );
  expect(describeLeftShort({ ...earlier, read_at: at(27, 22, 10) })).toBe(
    "988 of 1,000 left as of yesterday 22:10",
  );
});

test("a budget is in dollars, and without a limit no number is made up", () => {
  expect(describeLeftShort(budget)).toBe("$17.50 of $50.00 left");
  expect(describeQuota({ ...budget, resets_at: at(31, 2) })).toBe(
    "$17.50 of $50.00 left, back to $50.00 by 31 Dec 2026, 02:00",
  );
  const unlimited = { ...budget, limit: null, remaining: null };
  expect(describeLeftShort(unlimited)).toBeNull();
  expect(describeQuota(unlimited)).toBe(
    "No spending limit is set, and how much credit is left is unknown",
  );
});

test("a rejected key is told apart from a provider that did not answer", () => {
  expect(describeUnknown("Groq", { state: "failed", isKeyRejected: true })).toContain(
    "Groq rejected your API key",
  );
  expect(describeUnknown("Groq", { state: "failed", isKeyRejected: false })).toContain(
    "could not be read from Groq",
  );
});
