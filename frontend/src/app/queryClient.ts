import { QueryClient } from "@tanstack/react-query";

import { ApiError } from "../api/client";

const MAX_RETRIES = 2;
// Below 500, only a timeout or a rate limit can answer differently a moment later.
const RETRYABLE_CLIENT_ERRORS = [408, 429];

/** Retries a failed load, except an error answer from the API that asking again won't change. */
export function shouldRetry(failureCount: number, error: Error): boolean {
  if (
    error instanceof ApiError &&
    error.status < 500 &&
    !RETRYABLE_CLIENT_ERRORS.includes(error.status)
  ) {
    return false;
  }
  return failureCount < MAX_RETRIES;
}

/** The app's cache of data loaded from the API, shared by every page. */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    // A page loads again when it opens, not every time the browser tab gets focus.
    defaultOptions: { queries: { retry: shouldRetry, refetchOnWindowFocus: false } },
  });
}
