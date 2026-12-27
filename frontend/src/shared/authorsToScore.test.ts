import { expect, test } from "vitest";

import {
  authorGroups,
  chooseAuthors,
  describeChosenAuthors,
  isValidChoice,
} from "./authorsToScore";
import type { IngestionReport } from "./authorsToScore";

const report: IngestionReport = {
  authors_read: 4200,
  authors_kept: 4120,
  posts_read: 90000,
  posts_kept: 88000,
  rejected_authors: {},
  rejected_posts: {},
  population_counts: { Doctors: 2310, Nurses: 1810 },
  authors_without_population: 0,
};

const withPopulations = (
  population_counts: Record<string, number> | null,
  authors_without_population: number | null,
) => ({ ...report, population_counts, authors_without_population });

test("a dataset's groups are its populations by name, then the authors without one", () => {
  const groups = authorGroups(withPopulations({ Nurses: 1810, Doctors: 2310 }, 14));

  expect(groups.map(({ label, authors }) => [label, authors])).toEqual([
    ["Doctors", 2310],
    ["Nurses", 1810],
    ["No population", 14],
  ]);
  expect(groups[2].population).toBeNull();
});

test("a dataset without populations has one group of every author", () => {
  expect(authorGroups(withPopulations(null, null))).toEqual([
    { key: "", population: null, label: "All authors", authors: 4120 },
  ]);
});

const groups = authorGroups(withPopulations({ Doctors: 2310, Nurses: 1810 }, 0));

test("every author sends no populations", () => {
  const choice = chooseAuthors(groups, { Doctors: { checked: true, count: "20" } }, true);

  expect(choice).toEqual({ populations: undefined, authors: 4120, errors: {}, description: "" });
});

test("a sample of one population and all of the other", () => {
  const choice = chooseAuthors(groups, { Doctors: { checked: true, count: "20" } }, false);

  expect(choice.populations).toEqual([
    { population: "Doctors", authors: 20 },
    { population: "Nurses", authors: null },
  ]);
  expect(choice.authors).toBe(1830);
  expect(choice.description).toBe("Doctors 20 of 2,310 · Nurses 1,810");
  expect(isValidChoice(choice)).toBe(true);
});

test("an unchecked population is not scored, and none checked can't start", () => {
  const nursesOnly = chooseAuthors(groups, { Doctors: { checked: false, count: "" } }, false);
  const none = chooseAuthors(
    groups,
    { Doctors: { checked: false, count: "" }, Nurses: { checked: false, count: "5" } },
    false,
  );

  expect(nursesOnly.populations).toEqual([{ population: "Nurses", authors: null }]);
  expect(isValidChoice(none)).toBe(false);
});

test.each(["0", "2311", "2.5", "x"])("a count of %s is an error", (count) => {
  const choice = chooseAuthors(groups, { Doctors: { checked: true, count } }, false);

  expect(choice.errors).toEqual({ Doctors: "Enter a whole number from 1 to 2,310." });
  expect(isValidChoice(choice)).toBe(false);
});

test("a sample of a dataset without populations needs no population name", () => {
  const all = authorGroups(withPopulations(null, null));

  const choice = chooseAuthors(all, { "": { checked: true, count: "50" } }, false);

  expect(choice.populations).toEqual([{ population: null, authors: 50 }]);
  expect(choice.description).toBe("50 of 4,120");
});

test("a run's details name each chosen population and how many of it", () => {
  const populations = [
    { population: "Doctors", authors: 20 },
    { population: null, authors: null },
  ];

  expect(describeChosenAuthors(populations, true)).toBe(
    "Doctors: a random sample of 20 · No population: all",
  );
  expect(describeChosenAuthors(undefined, true)).toBe("All authors");
});

test("a run on a dataset without populations names no population", () => {
  expect(describeChosenAuthors([{ population: null, authors: 1500 }], false)).toBe(
    "A random sample of 1,500 authors",
  );
  expect(describeChosenAuthors([{ population: null, authors: null }], false)).toBe("All authors");
});
