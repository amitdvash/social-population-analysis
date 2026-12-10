import { expect, test } from "vitest";

import { ApiError } from "../api/client";
import { shouldRetry } from "./queryClient";

test("retries a network error or a server error twice", () => {
  const serverError = new ApiError(502, { code: "http_error", message: "Bad gateway." });

  for (const error of [new TypeError("Failed to fetch"), serverError]) {
    expect(shouldRetry(0, error)).toBe(true);
    expect(shouldRetry(1, error)).toBe(true);
    expect(shouldRetry(2, error)).toBe(false);
  }
});

test("doesn't retry an error answer below 500, such as no access or not found", () => {
  for (const status of [401, 403, 404, 422]) {
    expect(shouldRetry(0, new ApiError(status, { code: "error", message: "No." }))).toBe(false);
  }
});
