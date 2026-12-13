import { vi } from "vitest";

import type { components } from "./schema";

type Reply = { status: number; body?: unknown };

/** The API calls a test answers, by method and path, e.g. "GET /api/auth/me". */
export type FakeRoutes = Record<string, Reply | ((request: Request) => Reply)>;

/**
 * Answers the test's API calls from `routes`; a call with no route fails. Returns the
 * requests made, in order. Works because setupTests.ts replaces the global fetch.
 */
export function fakeApi(routes: FakeRoutes): Request[] {
  const requests: Request[] = [];
  vi.mocked(fetch).mockImplementation(async (input) => {
    const request = input as Request;
    requests.push(request);
    const route = `${request.method} ${new URL(request.url).pathname}`;
    const reply = routes[route];
    if (!reply) throw new Error(`fakeApi has no answer for ${route}`);
    const { status, body } = typeof reply === "function" ? reply(request) : reply;
    return new Response(body === undefined ? null : JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
  return requests;
}

type Profile = components["schemas"]["ProfileOut"];

/** A logged-in researcher; `overrides` changes single fields. */
export function aProfile(overrides: Partial<Profile> = {}): Profile {
  return {
    id: 2,
    email: "omri.h@example.com",
    full_name: "Omri Hershkovich",
    role: "admin",
    must_change_password: false,
    ...overrides,
  };
}

export const notLoggedIn: Reply = {
  status: 401,
  body: { code: "not_authenticated", message: "Not logged in, or the session has expired." },
};

/**
 * Makes the answers to POST calls arrive `ms` later, after `fakeApi`, so a test can act
 * while a request is still in flight.
 */
export function delayPosts(ms: number): void {
  const answer = vi.mocked(fetch).getMockImplementation();
  if (!answer) throw new Error("Call fakeApi first.");
  vi.mocked(fetch).mockImplementation(async (input, init) => {
    if ((input as Request).method === "POST")
      await new Promise((resolve) => setTimeout(resolve, ms));
    return answer(input, init);
  });
}
