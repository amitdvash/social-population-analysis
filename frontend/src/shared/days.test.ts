import { expect, test } from "vitest";

import { dateErrors } from "./days";

const days = { first: "2026-02-10", last: "2026-03-20" };

test("days within the posts' days, in order, have no error", () => {
  expect(dateErrors("2026-02-10", "2026-03-20", days)).toEqual({});
});

test("a day that isn't one, or is outside the posts' days, says how to fix it", () => {
  expect(dateErrors("2026-02-30", "2026-03-21", days)).toEqual({
    from: "Enter a date as DD MMM YYYY, e.g. 01 Mar 2026.",
    to: "Choose a date from 10 Feb 2026 to 20 Mar 2026.",
  });
});

test("a To before From is the To's error", () => {
  expect(dateErrors("2026-03-01", "2026-02-20", days)).toEqual({
    to: "Choose a date on or after From.",
  });
});
