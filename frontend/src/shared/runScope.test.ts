import { expect, test } from "vitest";

import { authorGroups, type IngestionReport } from "./authorsToScore";
import {
  countParams,
  describeRunScope,
  scopeParams,
  sharedRunParameters,
  WHOLE_DATASET,
} from "./runScope";

const report: IngestionReport = {
  authors_read: 4200,
  authors_kept: 4125,
  posts_read: 812430,
  posts_kept: 812430,
  rejected_authors: {},
  rejected_posts: {},
  population_counts: { Doctors: 2310, Nurses: 1810 },
  authors_without_population: 5,
};
const groups = authorGroups(report);
const days = { first: "2020-03-01", last: "2021-12-31" };

test("the whole dataset sends nothing", () => {
  expect(scopeParams(groups, WHOLE_DATASET, days)).toEqual({});
});

test("a date that is the dataset's own first or last day is no filter", () => {
  const scope = { ...WHOLE_DATASET, from: "2020-03-01", to: "2021-06-30" };

  expect(scopeParams(groups, scope, days)).toEqual({
    post_filters: [{ kind: "date_range", last_day: "2021-06-30" }],
  });
});

test("populations, a sample, dates and languages make the run's params", () => {
  const scope = {
    ...WHOLE_DATASET,
    everyone: false,
    picks: {
      Doctors: { checked: true, count: "20" },
      Nurses: { checked: false, count: "" },
    },
    from: "2021-01-01",
    languages: ["en"],
  };

  expect(scopeParams(groups, scope, days)).toEqual({
    populations: [
      { population: "Doctors", authors: 20 },
      { population: null, authors: null },
    ],
    post_filters: [
      { kind: "date_range", first_day: "2021-01-01" },
      { kind: "languages", languages: ["en"] },
    ],
  });
});

test("the count takes every chosen population in full, a sample not yet valid too", () => {
  const scope = {
    ...WHOLE_DATASET,
    everyone: false,
    picks: { Doctors: { checked: true, count: "abc" }, Nurses: { checked: false, count: "" } },
  };

  expect(countParams(groups, scope, days)).toEqual({
    populations: [
      { population: "Doctors", authors: null },
      { population: null, authors: null },
    ],
  });
});

test.each([
  [{ dataset_id: 2 }, true, "All authors, all posts"],
  [
    { dataset_id: 2, populations: [{ population: "Nurses", authors: null }] },
    true,
    "Nurses: all, all posts",
  ],
  [
    { dataset_id: 3, populations: [{ population: null, authors: 40 }], sample_seed: 7 },
    false,
    "A random sample of 40 authors, all posts",
  ],
  [
    { dataset_id: 2, post_filters: [{ kind: "date_range", first_day: "2021-01-01" }] },
    true,
    "All authors · Posts from 1 Jan 2021",
  ],
  [
    {
      dataset_id: 2,
      post_filters: [
        { kind: "date_range", last_day: "2021-06-30" },
        { kind: "languages", languages: ["en", "he"] },
      ],
    },
    true,
    "All authors · Posts up to 30 Jun 2021 · Languages: en, he",
  ],
])("describeRunScope(%j, hasPopulations: %s) reads %j", (params, hasPopulations, text) => {
  expect(describeRunScope(params, hasPopulations)).toBe(text);
});

test.each([
  [{}, "All"],
  [{ first_day: "2021-01-01", last_day: "2021-12-31" }, "1 Jan 2021 to 31 Dec 2021"],
  [{ first_day: "2021-01-01" }, "From 1 Jan 2021"],
  [{ last_day: "2021-06-30" }, "Up to 30 Jun 2021"],
])("the dates row of a run on %j reads %j", (days, text) => {
  const postFilters = Object.keys(days).length > 0 ? [{ kind: "date_range", ...days }] : undefined;
  const shared = sharedRunParameters({ dataset_id: 2, post_filters: postFilters }, true);

  expect(shared).toEqual({
    authors: "All authors",
    dates: text,
    languages: "All",
    sampleSeed: null,
  });
});
