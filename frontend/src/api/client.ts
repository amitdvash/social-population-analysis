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

/** No answer from the server at all: the browser is offline, or the server is down. */
export class NetworkError extends Error {
  constructor(cause: unknown) {
    super("The server didn't answer.", { cause });
    this.name = "NetworkError";
  }
}

/** Where the API answers: the page's own origin, unless VITE_API_URL says otherwise. */
export const API_BASE_URL = import.meta.env.VITE_API_URL || window.location.origin;

export const api = createClient<paths>({
  baseUrl: API_BASE_URL,
  // Sends the session cookie. Only the page's own origin works: the backend enables no
  // CORS and the cookie is SameSite=Lax.
  credentials: "include",
});

function listeners() {
  const set = new Set<() => void>();
  return {
    subscribe(listener: () => void): () => void {
      set.add(listener);
      return () => {
        set.delete(listener);
      };
    },
    notify: () => set.forEach((listener) => listener()),
  };
}

const loggedOut = listeners();
const passwordChangeRequired = listeners();

/** Calls `listener` on every 401 from the API. Returns a function that unsubscribes it. */
export const onLoggedOut = loggedOut.subscribe;

/**
 * Calls `listener` on every 403 that asks the user to change their temporary password
 * first. Returns a function that unsubscribes it.
 */
export const onPasswordChangeRequired = passwordChangeRequired.subscribe;

/**
 * Returns the data of an `api` call, or throws an `ApiError` if the API answered with an
 * error status, or a `NetworkError` if no answer arrived. Usage: `const project = await unwrap(api.GET("/api/projects/{project_id}", ...))`.
 */
export async function unwrap<Data>(
  call: Promise<{ data?: Data; error?: unknown; response: Response }>,
): Promise<Data> {
  // fetch rejects with a TypeError only when no answer arrives. Anything else, such as a
  // SyntaxError from an answer that isn't JSON, means the server did answer.
  const { data, error, response } = await call.catch((cause: unknown) => {
    throw cause instanceof TypeError ? new NetworkError(cause) : cause;
  });
  if (!response.ok) {
    const apiError = new ApiError(
      response.status,
      isErrorBody(error) ? error : unexpectedError(response),
    );
    if (apiError.status === 401) loggedOut.notify();
    if (apiError.status === 403 && apiError.code === "password_change_required") {
      passwordChangeRequired.notify();
    }
    throw apiError;
  }
  // undefined only for an answer with no body (204), whose Data type is undefined too.
  return data as Data;
}

// An error that did not come from the API itself, e.g. an HTML 502 page from nginx.
function unexpectedError(response: Response): ErrorBody {
  // nginx answers its rate limit on the password and reset endpoints with a bare 429.
  if (response.status === 429) {
    return {
      code: "too_many_requests",
      message: "Too many attempts. Wait a minute and try again.",
    };
  }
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
