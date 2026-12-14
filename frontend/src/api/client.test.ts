import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  NetworkError,
  api,
  onLoggedOut,
  onPasswordChangeRequired,
  unwrap,
} from "./client";

// openapi-fetch reads globalThis.fetch when the client is created, on import.
const fetchMock = vi.hoisted(() => {
  const mock = vi.fn<(request: Request) => Promise<Response>>();
  vi.stubGlobal("fetch", mock);
  return mock;
});

function respond(status: number, body: unknown) {
  fetchMock.mockResolvedValueOnce(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
}

function getProject() {
  return unwrap(api.GET("/api/projects/{project_id}", { params: { path: { project_id: 7 } } }));
}

afterEach(() => {
  fetchMock.mockReset();
});

describe("api client", () => {
  it("returns the data of a successful call", async () => {
    respond(200, { status: "ok" });

    await expect(unwrap(api.GET("/api/health"))).resolves.toEqual({ status: "ok" });
  });

  it("resolves a call with no body (204) to undefined", async () => {
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));

    await expect(unwrap(api.POST("/api/auth/logout"))).resolves.toBeUndefined();
  });

  it("sends the session cookie", async () => {
    respond(200, { status: "ok" });

    await unwrap(api.GET("/api/health"));

    const request = fetchMock.mock.calls[0][0];
    expect(request.credentials).toBe("include");
    expect(new URL(request.url).pathname).toBe("/api/health");
  });

  it("turns an ErrorResponse into an ApiError", async () => {
    const details = [{ location: "path", field: "project_id", message: "Not a number" }];
    respond(422, { code: "validation_error", message: "Invalid request.", details });

    const error = await getProject().catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 422,
      code: "validation_error",
      message: "Invalid request.",
      details,
    });
  });

  it("turns an error that is not an ErrorResponse into an ApiError", async () => {
    fetchMock.mockResolvedValueOnce(new Response("<html>Bad Gateway</html>", { status: 502 }));

    await expect(getProject()).rejects.toMatchObject({
      status: 502,
      code: "http_error",
      message: "Request failed with status 502.",
    });
  });

  it("turns a request that gets no answer into a NetworkError", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));

    await expect(getProject()).rejects.toBeInstanceOf(NetworkError);
  });

  it("doesn't blame the network for an answer that isn't JSON", async () => {
    fetchMock.mockResolvedValueOnce(new Response("<html>Index</html>", { status: 200 }));

    const error = await getProject().catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(SyntaxError);
  });

  it("turns nginx's bare 429 into a message that says to wait", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response("<html>Too Many Requests</html>", { status: 429 }),
    );

    await expect(getProject()).rejects.toMatchObject({
      status: 429,
      message: "Too many attempts. Wait a minute and try again.",
    });
  });

  it("reports a 401 as logged out", async () => {
    const listener = vi.fn();
    const unsubscribe = onLoggedOut(listener);
    respond(401, { code: "unauthorized", message: "Not logged in." });

    await expect(getProject()).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenCalledOnce();

    unsubscribe();
    respond(401, { code: "unauthorized", message: "Not logged in." });
    await expect(getProject()).rejects.toBeInstanceOf(ApiError);
    expect(listener).toHaveBeenCalledOnce();
  });

  it("does not report other errors as logged out", async () => {
    const listener = vi.fn();
    const unsubscribe = onLoggedOut(listener);
    respond(403, { code: "forbidden", message: "Not a member of this project." });

    await expect(getProject()).rejects.toMatchObject({ status: 403 });
    expect(listener).not.toHaveBeenCalled();
    unsubscribe();
  });

  it("reports a 403 that asks for a password change, and no other 403", async () => {
    const listener = vi.fn();
    const unsubscribe = onPasswordChangeRequired(listener);
    respond(403, { code: "admin_required", message: "Only an admin can do this." });
    await expect(getProject()).rejects.toMatchObject({ status: 403 });
    expect(listener).not.toHaveBeenCalled();

    respond(403, { code: "password_change_required", message: "Change your password." });
    await expect(getProject()).rejects.toMatchObject({ code: "password_change_required" });
    expect(listener).toHaveBeenCalledOnce();
    unsubscribe();
  });
});
