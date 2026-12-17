import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { unmockElementWidths } from "./shared/mockElementWidths";

// openapi-fetch keeps the fetch it finds when src/api/client.ts loads, so it is replaced
// here, before any test imports the client; tests answer it with fakeApi().
vi.stubGlobal("fetch", vi.fn());

afterEach(() => {
  cleanup();
  // Set by mockScreenWidth(); jsdom has none of its own.
  Reflect.deleteProperty(window, "matchMedia");
  unmockElementWidths();
  vi.mocked(fetch).mockReset();
});
