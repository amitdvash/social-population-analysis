import { expect, test } from "vitest";

import { POPULATION_COLORS, tokens } from "../../design-system/theme";
import type { DatasetStats, IngestionReport } from "./api";
import {
  authorsPerPopulation,
  dateRange,
  formatBucket,
  formatPeriod,
  populationsOf,
  postsOverTimeSeries,
} from "./datasetStats";

const report = (
  population_counts: Record<string, number> | null,
  authors_without_population: number | null,
): IngestionReport => ({
  authors_read: 10,
  authors_kept: 10,
  posts_read: 100,
  posts_kept: 100,
  rejected_authors: {},
  rejected_posts: {},
  population_counts,
  authors_without_population,
});

const stats: DatasetStats = {
  period: "month",
  posts_over_time: [
    {
      start: "2020-01-01",
      posts_by_population: [
        { population: "Nurses", posts: 4 },
        { population: null, posts: 1 },
      ],
    },
    { start: "2020-02-01", posts_by_population: [] },
    { start: "2020-03-01", posts_by_population: [{ population: "Doctors", posts: 6 }] },
  ],
  posts_per_author: [],
};

test("formats a period in UTC, so the tests' New York time doesn't move it a month back", () => {
  expect(formatPeriod("2020-01-01", "month")).toBe("Jan 2020");
  expect(formatPeriod("2020-01-01", "year")).toBe("2020");
});

test("populations come in alphabetical order, with the authors without one last", () => {
  expect(populationsOf(report({ Nurses: 3, Doctors: 6 }, 1))).toEqual(["Doctors", "Nurses", null]);
  expect(populationsOf(report({ Nurses: 3, Doctors: 6 }, 0))).toEqual(["Doctors", "Nurses"]);
  expect(populationsOf(report(null, null))).toEqual([]);
});

test("posts over time are one series per population, in its colour, with 0 where it has none", () => {
  expect(postsOverTimeSeries(stats, report({ Nurses: 3, Doctors: 6 }, 1))).toEqual([
    { label: "Doctors", color: POPULATION_COLORS[0], values: [0, 0, 6] },
    { label: "Nurses", color: POPULATION_COLORS[1], values: [4, 0, 0] },
    { label: "No population", color: tokens.color.surfaceSecondary, values: [1, 0, 0] },
  ]);
});

test("without a population column the posts are one series in the site's orange", () => {
  expect(postsOverTimeSeries(stats, report(null, null))).toEqual([
    { label: "Posts", color: tokens.color.accent, values: [5, 0, 6] },
  ]);
});

test("authors per population keep each population's colour, and need a population column", () => {
  expect(authorsPerPopulation(report({ Nurses: 3, Doctors: 6 }, 1))).toEqual({
    categories: ["Doctors", "Nurses", "No population"],
    colors: [POPULATION_COLORS[0], POPULATION_COLORS[1], tokens.color.surfaceSecondary],
    values: [6, 3, 1],
  });
  expect(authorsPerPopulation(report(null, null))).toBeNull();
});

test("a bucket reads as one number, a range, or an open end", () => {
  expect(formatBucket({ min_posts: 0, max_posts: 0, authors: 1 })).toBe("0");
  expect(formatBucket({ min_posts: 11, max_posts: 50, authors: 1 })).toBe("11–50");
  expect(formatBucket({ min_posts: 501, max_posts: null, authors: 1 })).toBe("500+");
});

test("the date range is how many periods it spans, from the first to the last", () => {
  expect(dateRange(stats)).toEqual({ span: "3 months", dates: "Jan 2020 – Mar 2020" });
  expect(
    dateRange({ ...stats, period: "year", posts_over_time: stats.posts_over_time.slice(0, 1) }),
  ).toEqual({ span: "1 year", dates: "2020" });
});
