import { ApiError } from "../api/client";

/**
 * The API's own message when the API itself refused, since the backend words its errors
 * for the user; `fallback` for any other failure, such as no connection.
 */
export function messageOf(error: unknown, fallback: string): string {
  return error instanceof ApiError && error.code !== "http_error" ? error.message : fallback;
}
