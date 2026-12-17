import { ApiError } from "../../api/client";

// The upload's own errors, whose API message says what to change; any other failure keeps
// the wizard's generic message and Try again.
const FIXABLE_UPLOAD_ERRORS = [
  "dataset_name_taken",
  "file_too_large",
  "unknown_column",
  "too_many_populations",
  "unreadable_csv",
  "no_posts_kept",
];
// nginx refuses a request over 10 GB with its own 413 page, before the API sees it.
const FILES_TOO_LARGE_TOGETHER = "The two files together are larger than 10 GB.";

/** The API's message for an upload error the user can fix; undefined for any other. */
export function describeUploadError(error: unknown): string | undefined {
  if (!(error instanceof ApiError)) return undefined;
  if (error.status === 413 && error.code === "http_error") {
    return `${FILES_TOO_LARGE_TOGETHER} Nothing was saved.`;
  }
  if (!FIXABLE_UPLOAD_ERRORS.includes(error.code)) return undefined;
  return `${error.message} Nothing was saved.`;
}
