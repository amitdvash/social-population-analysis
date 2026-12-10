import { QueryClient } from "@tanstack/react-query";

import { ApiError } from "../api/client";

const MAX_RETRIES = 2;

/** Retries a failed load, except an error answer from the API below 500: asking again won't change it. */
export function shouldRetry(failureCount: number, error: Error): boolean {
  if (error instanceof ApiError && error.status < 500) return false;
  return failureCount < MAX_RETRIES;
}

/** The app's cache of data loaded from the API, shared by every page. */
export function createQueryClient(): QueryClient {
  return new QueryClient({ defaultOptions: { queries: { retry: shouldRetry } } });
}
