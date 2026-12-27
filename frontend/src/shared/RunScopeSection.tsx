import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import {
  Callout,
  DateField,
  KeyValueList,
  MultiSelectField,
  TextInputField,
} from "../design-system";
import { tokens } from "../design-system/theme";
import { AuthorsToScoreField } from "./AuthorsToScoreField";
import type { DatasetOut } from "./datasets";
import { formatCount } from "./format";
import { Loaded } from "./Loaded";
import { populationLabel } from "./populations";
import { postDaysOf, type PostScope, type RunScope, type SelectionCount } from "./runScope";
import { useRunScope, type RunScopeState } from "./useRunScope";

// Two date fields side by side in a dialog's width.
const DATE_FIELD_WIDTH = 200;

export type RunScopeSectionProps = {
  dataset: DatasetOut;
  value: RunScope;
  onChange: (value: RunScope) => void;
};

const countOf = (count: number, unit: string) =>
  `${formatCount(count)} ${count === 1 ? unit : `${unit}s`}`;
const authorsAndPosts = ({ authors, posts }: { authors: number; posts: number }) =>
  `${countOf(authors, "author")} · ${countOf(posts, "post")}`;

/** The matching authors and posts, in all and per population, with each population's sample. */
function Counts({
  count,
  hasPopulations,
  populations,
}: {
  count: SelectionCount;
  hasPopulations: boolean;
  populations: RunScopeState["populations"];
}) {
  const sampleOf = (population: string | null) =>
    populations?.find((choice) => choice.population === population)?.authors ?? null;
  const withSample = (text: string, population: string | null) => {
    const sample = sampleOf(population);
    return sample === null ? text : `${text} · a sample of ${countOf(sample, "author")}`;
  };
  const items = hasPopulations
    ? [
        { label: "Matching", value: authorsAndPosts(count) },
        ...count.populations.map((row) => ({
          label: populationLabel(row.population, hasPopulations),
          value: withSample(authorsAndPosts(row), row.population),
        })),
      ]
    : [{ label: "Matching", value: withSample(authorsAndPosts(count), null) }];
  return (
    <>
      <KeyValueList items={items} />
      {populations?.some((choice) => choice.authors !== null) && (
        <Typography variant="small" sx={{ color: "text.secondary" }}>
          The counts are before sampling. A sample&apos;s posts are known only when the run starts;
          the runs list then shows the authors and posts it reads.
        </Typography>
      )}
    </>
  );
}

/** The dates and languages to read, from the dataset's own days and languages, and the counts. */
function PostFields({
  postScope,
  state,
  hasPopulations,
  value,
  onChange,
}: {
  postScope: PostScope;
  state: RunScopeState;
  hasPopulations: boolean;
  value: RunScope;
  onChange: (value: RunScope) => void;
}) {
  const days = postDaysOf(postScope);
  const { count, errors } = state;
  return (
    <>
      <Box sx={{ display: "flex", flexWrap: "wrap", gap: tokens.space.md }}>
        <Box sx={{ width: DATE_FIELD_WIDTH, maxWidth: "100%" }}>
          <DateField
            label="From"
            value={value.from || days.first}
            onChange={(from) => onChange({ ...value, from })}
            min={days.first}
            max={days.last}
            error={errors.from}
          />
        </Box>
        <Box sx={{ width: DATE_FIELD_WIDTH, maxWidth: "100%" }}>
          <DateField
            label="To"
            value={value.to || days.last}
            onChange={(to) => onChange({ ...value, to })}
            min={days.first}
            max={days.last}
            error={errors.to}
          />
        </Box>
      </Box>
      {postScope.languages !== null && (
        <MultiSelectField
          label="Languages"
          placeholder="All languages"
          helperText="Once you choose a language, posts without one are left out."
          value={value.languages}
          onChange={(languages) => onChange({ ...value, languages })}
          options={postScope.languages.map(({ language, posts }) => ({
            value: language,
            label: `${language} · ${countOf(posts, "post")}`,
          }))}
        />
      )}
      {count && (
        <Loaded
          load={count.load}
          onRetry={count.retry}
          errorMessage="The matching authors and posts weren't counted."
          loadingVariant="spinner"
        >
          {(loaded) => (
            <Counts
              count={loaded}
              hasPopulations={hasPopulations}
              populations={state.populations}
            />
          )}
        </Loaded>
      )}
    </>
  );
}

/**
 * A run form's "What to analyze": which authors, each population in full or as a sample, and
 * which of their posts, by dates and languages, with the authors and posts that match. Any
 * module's run form can hold it; `useRunScope` gives the form what the run sends.
 */
export function RunScopeSection({ dataset, value, onChange }: RunScopeSectionProps) {
  const state = useRunScope(dataset, value);
  const { groups, postScope, errors } = state;
  const hasPopulations = dataset.report.population_counts !== null;

  return (
    <Box
      component="section"
      aria-label="What to analyze"
      sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}
    >
      <Typography variant="label" component="h3">
        What to analyze
      </Typography>
      <AuthorsToScoreField
        groups={groups}
        everyone={value.everyone}
        onEveryoneChange={(everyone) => onChange({ ...value, everyone })}
        picks={value.picks}
        onPickChange={(key, pick) => onChange({ ...value, picks: { ...value.picks, [key]: pick } })}
        errors={errors.authors}
      />
      {state.isSampled && (
        <TextInputField
          label="Sample seed (optional)"
          type="number"
          helperText="The same seed on the same choice draws the same authors. Empty draws a new sample."
          value={value.sampleSeed}
          onChange={(sampleSeed) => onChange({ ...value, sampleSeed })}
          error={errors.sampleSeed}
        />
      )}
      <Loaded
        load={postScope.load}
        onRetry={postScope.retry}
        errorMessage="The dataset's dates and languages didn't load."
        loadingVariant="spinner"
      >
        {(loaded) => (
          <PostFields
            postScope={loaded}
            state={state}
            hasPopulations={hasPopulations}
            value={value}
            onChange={onChange}
          />
        )}
      </Loaded>
      {state.blocker && <Callout tone="warning">{state.blocker}</Callout>}
    </Box>
  );
}
