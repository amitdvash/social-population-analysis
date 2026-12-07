import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

type ErrorBody = components["schemas"]["ErrorResponse"];

/** An error answer from the API, with the fields of its shared ErrorResponse body. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: ErrorBody["details"];

  constructor(status: number, body: ErrorBody) {
    super(body.message);
    this.name = "ApiError";
    this.status = status;
    this.code = body.code;
    this.details = body.details;
  }
}

export const api = createClient<paths>({
  baseUrl: import.meta.env.VITE_API_URL || window.location.origin,
  // Sends the session cookie. Only the page's own origin works: the backend enables no
  // CORS and the cookie is SameSite=Lax.
  credentials: "include",
});

const loggedOutListeners = new Set<() => void>();

/** Calls `listener` on every 401 from the API. Returns a function that unsubscribes it. */
export function onLoggedOut(listener: () => void): () => void {
  loggedOutListeners.add(listener);
  return () => {
    loggedOutListeners.delete(listener);
  };
}

/**
 * Returns the data of an `api` call, or throws an `ApiError` if the API answered with an
 * error status. Usage: `const project = await unwrap(api.GET("/api/projects/{project_id}", ...))`.
 */
export async function unwrap<Data>(
  call: Promise<{ data?: Data; error?: unknown; response: Response }>,
): Promise<Data> {
  const { data, error, response } = await call;
  if (!response.ok) {
    if (response.status === 401) {
      loggedOutListeners.forEach((listener) => listener());
    }
    throw new ApiError(response.status, isErrorBody(error) ? error : unexpectedError(response));
  }
  // undefined only for an answer with no body (204), whose Data type is undefined too.
  return data as Data;
}

// An error that did not come from the API itself, e.g. an HTML 502 page from nginx.
function unexpectedError(response: Response): ErrorBody {
  return { code: "http_error", message: `Request failed with status ${response.status}.` };
}

function isErrorBody(value: unknown): value is ErrorBody {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as ErrorBody).code === "string" &&
    typeof (value as ErrorBody).message === "string"
  );
}
