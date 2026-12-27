import {
  authorGroups,
  chooseAuthors,
  WHOLE_GROUP,
  type AuthorGroup,
  type PopulationChoice,
} from "./authorsToScore";
import type { DatasetOut } from "./datasets";
import { dateErrors } from "./days";
import { formatCount } from "./format";
import {
  countParams,
  countSelection,
  getPostScope,
  postDaysOf,
  scopeParams,
  type PostScope,
  type RunScope,
  type ScopeParams,
  type SelectionCount,
} from "./runScope";
import { useDebounced } from "./useDebounced";
import { useLoad, type Load } from "./useLoad";

// Counts again once the choice has stayed the same this long, not on every key typed.
export const COUNT_DELAY_MS = 400;

/** What a run sends for its scope. */
export type RunScopeParams = ScopeParams & { sample_seed?: number };

export type ScopeErrors = {
  /** By group key, as AuthorsToScoreField takes them. */
  authors: Record<string, string>;
  from?: string;
  to?: string;
  sampleSeed?: string;
};

export type RunScopeState = {
  groups: AuthorGroup[];
  postScope: { load: Load<PostScope>; retry: () => void };
  /**
   * The count of what the scope reads before its samples, isCurrent once it counts this scope;
   * null while the scope can't be counted: no population, a wrong date, or the days not loaded.
   */
  count: { load: Load<SelectionCount>; retry: () => void; isCurrent: boolean } | null;
  /** The chosen populations, each in full or as a sample; undefined for every author. */
  populations: PopulationChoice[] | undefined;
  /** Whether some population is a sample, so a seed can be set. */
  isSampled: boolean;
  errors: ScopeErrors;
  /** Why a run of this scope would read nothing, once it is counted; null otherwise. */
  blocker: string | null;
  /** What the run sends, once the scope is counted and valid; null until then. */
  params: RunScopeParams | null;
};

const hasErrors = ({ authors, ...fields }: ScopeErrors) =>
  Object.keys(authors).length > 0 || Object.values(fields).some(Boolean);

/** The errors of samples larger than, or populations without, the authors the count found. */
function countErrors(
  groups: AuthorGroup[],
  scope: RunScope,
  count: SelectionCount,
): Record<string, string> {
  const errors: Record<string, string> = {};
  // Every author is read in full; a sample typed before choosing that is ignored.
  if (scope.everyone) return errors;
  for (const { population, authors } of count.populations) {
    const group = groups.find((candidate) => candidate.population === population);
    if (!group) continue;
    if (authors === 0) {
      errors[group.key] = "None of these authors has a post in the chosen dates and languages.";
      continue;
    }
    const sample = (scope.picks[group.key] ?? WHOLE_GROUP).count.trim();
    if (sample !== "" && Number(sample) > authors) {
      errors[group.key] =
        `Only ${formatCount(authors)} of these authors have a post that matches. Enter at most ${formatCount(authors)}.`;
    }
  }
  return errors;
}

/**
 * Everything a run form needs about its "What to analyze": the dataset's days and languages,
 * the count of what the scope reads, its errors and what the run sends. The section and the
 * form that starts the run both call it; they share one request per key.
 */
export function useRunScope(dataset: DatasetOut | undefined, scope: RunScope): RunScopeState {
  const projectId = dataset?.project_id ?? 0;
  const datasetId = dataset?.id ?? 0;
  const groups = dataset ? authorGroups(dataset.report) : [];
  const postScope = useLoad(
    ["postScope", projectId, datasetId],
    () => getPostScope(projectId, datasetId),
    { enabled: dataset !== undefined },
  );
  const days = postScope.load.state === "done" ? postDaysOf(postScope.load.data) : null;

  const authorsChoice = chooseAuthors(groups, scope.picks, scope.everyone);
  const isSampled = (authorsChoice.populations ?? []).some((choice) => choice.authors !== null);
  const seed = scope.sampleSeed.trim();
  const dates = days ? dateErrors(scope.from || days.first, scope.to || days.last, days) : {};
  const noPopulation =
    !scope.everyone && groups.every((group) => !(scope.picks[group.key] ?? WHOLE_GROUP).checked);
  const countable = days !== null && !dates.from && !dates.to && !noPopulation;

  // The dataset goes into the debounced text with its params, so a count right after choosing
  // another dataset never sends the new dataset the previous one's choice.
  const request = countable
    ? JSON.stringify([projectId, datasetId, countParams(groups, scope, days)])
    : "";
  const counted = useDebounced(request, COUNT_DELAY_MS);
  const count = useLoad(
    ["selectionCount", counted],
    () => {
      const [countedProject, countedDataset, params] = JSON.parse(counted) as [
        number,
        number,
        ScopeParams,
      ];
      return countSelection(countedProject, countedDataset, params);
    },
    { enabled: counted !== "" },
  );
  const isCurrent = request !== "" && counted === request;
  const currentCount = isCurrent && count.load.state === "done" ? count.load.data : null;

  const errors: ScopeErrors = {
    authors: {
      ...(currentCount ? countErrors(groups, scope, currentCount) : {}),
      ...authorsChoice.errors,
    },
    ...dates,
    ...(isSampled &&
      seed !== "" &&
      !Number.isSafeInteger(Number(seed)) && {
        sampleSeed: "Enter a whole number, or leave it empty to draw a new sample.",
      }),
  };
  let blocker: string | null = null;
  if (noPopulation) blocker = "Choose at least one population to analyze.";
  else if (currentCount?.posts === 0) {
    blocker = "No posts match this choice. Choose other populations, dates or languages.";
  }

  const params: RunScopeParams | null =
    days && currentCount && blocker === null && !hasErrors(errors)
      ? {
          ...scopeParams(groups, scope, days),
          ...(isSampled && seed !== "" && { sample_seed: Number(seed) }),
        }
      : null;

  return {
    groups,
    postScope,
    count: request === "" ? null : { load: count.load, retry: count.retry, isCurrent },
    populations: authorsChoice.populations,
    isSampled,
    errors,
    blocker,
    params,
  };
}
