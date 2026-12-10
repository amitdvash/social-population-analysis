import { expect, test } from "vitest";

import { ApiError } from "../api/client";
import { shouldRetry } from "./queryClient";

const apiError = (status: number) => new ApiError(status, { code: "error", message: "No." });

test("retries a network error, a server error, a timeout or a rate limit twice", () => {
  for (const error of [
    new TypeError("Failed to fetch"),
    apiError(502),
    apiError(408),
    apiError(429),
  ]) {
    expect(shouldRetry(0, error)).toBe(true);
    expect(shouldRetry(1, error)).toBe(true);
    expect(shouldRetry(2, error)).toBe(false);
  }
});

test("doesn't retry an error answer that asking again won't change, such as no access", () => {
  for (const status of [401, 403, 404, 409, 422]) {
    expect(shouldRetry(0, apiError(status))).toBe(false);
  }
});
