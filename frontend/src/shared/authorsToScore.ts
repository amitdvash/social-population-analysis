import type { components } from "../api/schema";
import { formatCount } from "./format";
import { NO_POPULATION } from "./populations";

export type IngestionReport = components["schemas"]["IngestionReport"];
export type PopulationChoice = components["schemas"]["PopulationChoice"];

/** A group of a dataset's authors the run form offers: one population, or every author. */
export type AuthorGroup = {
  /** Unique in its dataset; "" for the authors without a population. */
  key: string;
  population: string | null;
  label: string;
  authors: number;
};

/** Whether a group is scored, and how many of its authors: "" for all of them. */
export type GroupPick = { checked: boolean; count: string };

/** A group the user hasn't touched is scored in full. */
export const WHOLE_GROUP: GroupPick = { checked: true, count: "" };

/** The groups of a dataset, by name; one group of every author when it has no populations. */
export function authorGroups(report: IngestionReport): AuthorGroup[] {
  if (report.population_counts === null) {
    return [{ key: "", population: null, label: "All authors", authors: report.authors_kept }];
  }
  const groups: AuthorGroup[] = Object.entries(report.population_counts)
    .sort(([first], [second]) => first.localeCompare(second))
    .map(([name, authors]) => ({ key: name, population: name, label: name, authors }));
  if (report.authors_without_population) {
    groups.push({
      key: "",
      population: null,
      label: NO_POPULATION,
      authors: report.authors_without_population,
    });
  }
  return groups;
}

export type AuthorsChoice = {
  /** What the run sends; undefined scores every author. */
  populations: PopulationChoice[] | undefined;
  /** The error of each group's count, by its key. */
  errors: Record<string, string>;
};

/** What the chosen groups and counts send to the API. */
export function chooseAuthors(
  groups: AuthorGroup[],
  picks: Record<string, GroupPick>,
  everyone: boolean,
): AuthorsChoice {
  if (everyone) return { populations: undefined, errors: {} };
  const populations: PopulationChoice[] = [];
  const errors: Record<string, string> = {};
  for (const group of groups) {
    const pick = picks[group.key] ?? WHOLE_GROUP;
    if (!pick.checked) continue;
    const count = pick.count.trim();
    if (count === "") {
      populations.push({ population: group.population, authors: null });
      continue;
    }
    const sample = Number(count);
    if (!Number.isInteger(sample) || sample < 1 || sample > group.authors) {
      errors[group.key] = `Enter a whole number from 1 to ${formatCount(group.authors)}.`;
      continue;
    }
    populations.push({ population: group.population, authors: sample });
  }
  return { populations, errors };
}

/**
 * The authors a run scored, as its details say: "Doctors: a random sample of 20 · Nurses: all".
 * In a dataset without populations, "All authors" or "A random sample of 20 authors".
 */
export function describeChosenAuthors(
  populations: PopulationChoice[] | null | undefined,
  datasetHasPopulations: boolean,
): string {
  if (!populations) return "All authors";
  if (!datasetHasPopulations) {
    const sample = populations[0]?.authors;
    return typeof sample === "number"
      ? `A random sample of ${formatCount(sample)} authors`
      : "All authors";
  }
  return populations
    .map(({ population, authors }) => {
      const how =
        typeof authors === "number" ? `a random sample of ${formatCount(authors)}` : "all";
      return `${population ?? NO_POPULATION}: ${how}`;
    })
    .join(" · ");
}
