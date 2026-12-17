import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { ErrorBoundary } from "./ErrorBoundary";

let shouldCrash = true;

function Page() {
  if (shouldCrash) throw new Error("the page broke");
  return <h1>Datasets</h1>;
}

const boundary = (resetKey: string) => (
  <ErrorBoundary fallback={<p>Something went wrong</p>} resetKey={resetKey}>
    <Page />
  </ErrorBoundary>
);

beforeEach(() => {
  shouldCrash = true;
  // React logs every caught error; the test expects this one.
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => vi.restoreAllMocks());

test("a component that crashes shows the fallback instead of a blank screen", () => {
  render(boundary("/projects/1/datasets"));

  expect(screen.getByText("Something went wrong")).toBeTruthy();
  expect(screen.queryByRole("heading")).toBeNull();
});

test("a new reset key, such as another page's address, shows the page again", () => {
  const { rerender } = render(boundary("/projects/1/datasets"));
  shouldCrash = false;

  rerender(boundary("/projects/1/runs"));

  expect(screen.getByRole("heading", { name: "Datasets" })).toBeTruthy();
});
