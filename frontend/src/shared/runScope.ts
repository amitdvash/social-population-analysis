import { api, unwrap } from "../api/client";
import type { components } from "../api/schema";
import {
  chooseAuthors,
  describeChosenAuthors,
  WHOLE_GROUP,
  type AuthorGroup,
  type GroupPick,
  type IngestionReport,
  type PopulationChoice,
} from "./authorsToScore";
import type { PostDays } from "./days";
import { formatPeriod } from "./format";
import type { Run } from "./runs";

export type PostScope = components["schemas"]["PostScopeOut"];
export type SelectionCount = components["schemas"]["SelectionCount"];
export type PostFilter = components["schemas"]["DateRange"] | components["schemas"]["Languages"];

/** What a run form's "What to analyze" holds: which authors, and which of their posts. */
export type RunScope = {
  everyone: boolean;
  /** By group key, as AuthorsToScoreField takes them. */
  picks: Record<string, GroupPick>;
  /** YYYY-MM-DD, or NOT_A_DAY while what is typed isn't a day; "" for the first post day. */
  from: string;
  /** The same; "" for the last post day. */
  to: string;
  /** The `lang` values to keep; none keeps every post, also one without a language. */
  languages: string[];
  /** A whole number that draws the samples; "" draws new ones when the run is queued. */
  sampleSeed: string;
};

/** Every post of every author, the scope of a run whose form the researcher hasn't changed. */
export const WHOLE_DATASET: RunScope = {
  everyone: true,
  picks: {},
  from: "",
  to: "",
  languages: [],
  sampleSeed: "",
};

/** What a run's params and the count take from a scope; a field left out chooses everything. */
export type ScopeParams = { populations?: PopulationChoice[]; post_filters?: PostFilter[] };

/** The days of a post scope, as the date fields take them. */
export const postDaysOf = (postScope: PostScope): PostDays => ({
  first: postScope.first_post_day,
  last: postScope.last_post_day,
});

/**
 * The post filters of a scope's dates and languages. A date that is the dataset's own first
 * or last day is left out, so a run on every date has the same params as one before dates.
 */
function postFiltersOf(scope: RunScope, days: PostDays): PostFilter[] {
  const filters: PostFilter[] = [];
  const firstDay = scope.from && scope.from !== days.first ? scope.from : undefined;
  const lastDay = scope.to && scope.to !== days.last ? scope.to : undefined;
  if (firstDay || lastDay) {
    filters.push({
      kind: "date_range",
      ...(firstDay && { first_day: firstDay }),
      ...(lastDay && { last_day: lastDay }),
    });
  }
  if (scope.languages.length > 0) filters.push({ kind: "languages", languages: scope.languages });
  return filters;
}

/**
 * The request params of a scope: its populations, each in full or as a sample, and its post
 * filters. `days` are the dataset's first and last post day.
 */
export function scopeParams(groups: AuthorGroup[], scope: RunScope, days: PostDays): ScopeParams {
  const { populations } = chooseAuthors(groups, scope.picks, scope.everyone);
  const postFilters = postFiltersOf(scope, days);
  return {
    ...(populations && { populations }),
    ...(postFilters.length > 0 && { post_filters: postFilters }),
  };
}

/**
 * The scope's params with every chosen population in full, since the count takes no sample:
 * a sample size that isn't valid yet leaves its population counted.
 */
export function countParams(groups: AuthorGroup[], scope: RunScope, days: PostDays): ScopeParams {
  const inFull = Object.fromEntries(
    groups.map((group) => [group.key, { ...(scope.picks[group.key] ?? WHOLE_GROUP), count: "" }]),
  );
  return scopeParams(groups, { ...scope, picks: inFull }, days);
}

/** The dataset's first and last post day and its languages, for the run form's filters. */
export function getPostScope(projectId: number, datasetId: number): Promise<PostScope> {
  return unwrap(
    api.GET("/api/projects/{project_id}/datasets/{dataset_id}/post-scope", {
      params: { path: { project_id: projectId, dataset_id: datasetId } },
    }),
  );
}

/**
 * The authors and posts a run of these params would read before its samples, in all and per
 * chosen population, in their order.
 */
export function countSelection(
  projectId: number,
  datasetId: number,
  { populations, post_filters }: ScopeParams,
): Promise<SelectionCount> {
  return unwrap(
    api.POST("/api/projects/{project_id}/datasets/{dataset_id}/selection-count", {
      params: { path: { project_id: projectId, dataset_id: datasetId } },
      body: {
        ...(populations && { populations: populations.map((choice) => choice.population) }),
        ...(post_filters && { post_filters }),
      },
    }),
  );
}

export const isPopulationChoice = (value: unknown): value is PopulationChoice =>
  typeof value === "object" &&
  value !== null &&
  "population" in value &&
  (typeof value.population === "string" || value.population === null);

const isPostFilter = (value: unknown): value is PostFilter =>
  typeof value === "object" &&
  value !== null &&
  "kind" in value &&
  (value.kind === "date_range" || value.kind === "languages");

/** A run keeps only its dataset's id, and the dataset may be gone by now. */
export const datasetLabel = (dataset: { name: string } | undefined, datasetId: unknown) =>
  dataset?.name ?? `Dataset #${datasetId}`;

const formatDay = (day: string) => formatPeriod(day, "day");

/** "1 Jan 2021 to 31 Dec 2021", "From 1 Jan 2021" or "Up to 30 Jun 2021"; the languages "en, he". */
function describeFilterValue(filter: PostFilter): string {
  if (filter.kind === "languages") return filter.languages.join(", ");
  const { first_day: first, last_day: last } = filter;
  if (first && last) return `${formatDay(first)} to ${formatDay(last)}`;
  return first ? `From ${formatDay(first)}` : `Up to ${formatDay(last ?? "")}`;
}

function describeFilter(filter: PostFilter): string {
  const value = describeFilterValue(filter);
  if (filter.kind === "languages") return `Languages: ${value}`;
  if (filter.first_day && filter.last_day) return `Posts from ${value}`;
  return `Posts ${value.charAt(0).toLowerCase()}${value.slice(1)}`;
}

const postFiltersIn = (params: Record<string, unknown>) =>
  Array.isArray(params.post_filters) ? params.post_filters.filter(isPostFilter) : [];

function describeRunAuthors(params: Record<string, unknown>, hasPopulations: boolean) {
  const populations = Array.isArray(params.populations)
    ? params.populations.filter(isPopulationChoice)
    : null;
  return describeChosenAuthors(populations, hasPopulations);
}

/** The params that every analysis takes, which `sharedRunParameters` words with the dataset. */
export const SHARED_PARAMS = ["dataset_id", "populations", "post_filters", "sample_seed"];

/** What a run's params chose, a row for each, the same for every analysis. */
export function sharedRunParameters(params: Record<string, unknown>, hasPopulations: boolean) {
  const filtersOf = (kind: PostFilter["kind"]) =>
    postFiltersIn(params)
      .filter((filter) => filter.kind === kind)
      .map(describeFilterValue)
      .join(" · ") || "All";
  return {
    authors: describeRunAuthors(params, hasPopulations),
    dates: filtersOf("date_range"),
    languages: filtersOf("languages"),
    sampleSeed: typeof params.sample_seed === "number" ? String(params.sample_seed) : null,
  };
}

/**
 * What a run's params chose: its authors, then any date and language filters, e.g. "Doctors:
 * a random sample of 20 · Nurses: all · Posts from 1 Jan 2021 to 31 Dec 2021 · Languages: en,
 * he", or "All authors". It says nothing of the posts when no filter chose among them.
 */
export function describeRunChoice(params: Record<string, unknown>, hasPopulations: boolean) {
  const authors = describeRunAuthors(params, hasPopulations);
  return [authors, ...postFiltersIn(params).map(describeFilter)].join(" · ");
}

/** The same as a runs list shows it, where a run without filters reads "…, all posts". */
export function describeRunScope(params: Record<string, unknown>, hasPopulations: boolean) {
  const choice = describeRunChoice(params, hasPopulations);
  return postFiltersIn(params).length === 0 ? `${choice}, all posts` : choice;
}

/**
 * How many authors a run analyzes, from its dataset's report, for a run that recorded no
 * count: every author of its dataset, or the populations its params chose, each in full or as
 * a sample of at most its size. Null for a run with post filters, which the report can't count.
 */
export function runAuthorCount(run: Pick<Run, "params">, report: IngestionReport): number | null {
  const { populations, post_filters } = run.params;
  if (Array.isArray(post_filters)) return null;
  if (!Array.isArray(populations)) return report.authors_kept;
  return populations.filter(isPopulationChoice).reduce((total, choice) => {
    const groupSize =
      choice.population === null
        ? // In a dataset without populations, its authors are one group without a name.
          report.population_counts === null
          ? report.authors_kept
          : (report.authors_without_population ?? 0)
        : (report.population_counts?.[choice.population] ?? 0);
    const sample = typeof choice.authors === "number" ? choice.authors : groupSize;
    return total + Math.min(sample, groupSize);
  }, 0);
}
