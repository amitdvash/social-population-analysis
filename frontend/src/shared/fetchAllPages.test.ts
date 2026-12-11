import { expect, test, vi } from "vitest";

import { fetchAllPages } from "./fetchAllPages";

const items = (from: number, to: number) =>
  Array.from({ length: to - from + 1 }, (_, index) => ({ id: from + index }));

test("asks for the next page until it has every item", async () => {
  const fetchPage = vi.fn(async (page: number) => ({
    items: page === 1 ? items(1, 100) : items(101, 101),
    total: 101,
  }));

  const all = await fetchAllPages(fetchPage);

  expect(all).toHaveLength(101);
  expect(fetchPage.mock.calls).toEqual([
    [1, 100],
    [2, 100],
  ]);
});

test("skips an item that moved onto the next page between two requests", async () => {
  const fetchPage = vi.fn(async (page: number) => ({
    items: page === 1 ? items(1, 100) : items(100, 101),
    total: 101,
  }));

  expect(await fetchAllPages(fetchPage)).toHaveLength(101);
});

test("stops on an empty page even if the total says there is more", async () => {
  const fetchPage = vi.fn(async (page: number) => ({
    items: page === 1 ? items(1, 3) : [],
    total: 10,
  }));

  expect(await fetchAllPages(fetchPage)).toHaveLength(3);
});
