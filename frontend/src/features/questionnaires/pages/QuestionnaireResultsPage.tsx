import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";
import { Link, Navigate, useParams } from "react-router";

import {
  BarChart,
  Callout,
  CardGrid,
  DataTable,
  ErrorState,
  KeyValueList,
  PageHeader,
  SectionCard,
  StatCard,
  StrongCell,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { ApiError } from "../../../api/client";
import { formatCount, formatDate } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { NO_POPULATION, populationColor } from "../../../shared/populations";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import {
  getQuestionnaireResults,
  type QuestionnaireRun,
  type RunChoices,
  type RunSummary,
} from "../api";
import { AnswersPerItemChart } from "../components/AnswersPerItemChart";
import { AuthorsTable } from "../components/AuthorsTable";
import { capitalize, formatScore } from "../scores";

const PERMANENT_ERRORS = [404, 409];

const TABS = ["Scores", "Per item", "Authors", "Run details"] as const;
type ResultsTab = (typeof TABS)[number];
// The Scores tab previews the first items; Per item shows them all.
const PREVIEW_ITEMS = 3;

type AuthorsSummary = Pick<RunSummary, "authors_total" | "authors_by_outcome" | "traits" | "items">;

/** The authors to compare: one population, or everyone when the dataset has none. */
type Group = AuthorsSummary & { label: string; color: string };

function groupsOf(summary: RunSummary): Group[] {
  if (summary.populations.length === 0) {
    return [{ ...summary, label: "All authors", color: tokens.color.accent }];
  }
  // The API puts the authors without a population last, so the others keep their colours.
  return summary.populations.map((population, index) => ({
    ...population,
    label: population.name ?? NO_POPULATION,
    color: populationColor(population.name, index),
  }));
}

const UNSCORED = [
  ["not_enough_data", "with too little text"],
  ["invalid_response", "with no valid answer"],
  ["posts_too_long", "with posts too long for the model"],
  ["timed_out", "the model was too slow for"],
] as const;

/** "of 4,120 · 18 with too little text". */
function describeUnscored({ authors_total, authors_by_outcome }: AuthorsSummary): string {
  const reasons = UNSCORED.filter(([outcome]) => authors_by_outcome[outcome] > 0).map(
    ([outcome, reason]) => `${formatCount(authors_by_outcome[outcome])} ${reason}`,
  );
  return [`of ${formatCount(authors_total)}`, ...reasons].join(" · ");
}

type TraitRow = {
  id: string;
  trait: string;
  group: string;
  authors: number;
  mean: number | null;
  std: number | null;
};

const traitColumns: GridColDef<TraitRow>[] = [
  {
    field: "trait",
    headerName: "Trait",
    flex: 1,
    renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
  },
  { field: "group", headerName: "Population", width: 180 },
  {
    field: "authors",
    headerName: "Authors scored",
    type: "number",
    width: 190,
    valueFormatter: (authors: number) => formatCount(authors),
  },
  { field: "mean", headerName: "Mean", type: "number", width: 110, valueFormatter: formatScore },
  {
    field: "std",
    headerName: "Std. deviation",
    type: "number",
    width: 150,
    valueFormatter: formatScore,
  },
];

type ResultsProps = {
  projectId: number;
  run: QuestionnaireRun;
  summary: RunSummary;
  choices: RunChoices;
};

function Results({ projectId, run, summary, choices }: ResultsProps) {
  const [tab, setTab] = useState<ResultsTab>("Scores");
  const { params } = run;
  const questionnaire = choices.questionnaires.find(
    (candidate) => candidate.questionnaire_id === params.questionnaire_id,
  );
  const dataset = choices.datasets.find((candidate) => candidate.id === params.dataset_id);
  const model = choices.models.find(
    (candidate) => candidate.provider === params.provider && candidate.model === params.model,
  );
  const questionnaireName = questionnaire?.title ?? params.questionnaire_id;
  const datasetName = dataset?.name ?? `Dataset #${params.dataset_id}`;
  const modelName = model?.label ?? params.model;
  const title = `${questionnaireName} · ${datasetName}`;
  // The API scores only runs of a questionnaire it still has, so the scale is there.
  const scale = questionnaire?.scale ?? {};
  const lowest = Math.min(...Object.keys(scale).map(Number));
  const highest = Math.max(...Object.keys(scale).map(Number));
  const groups = groupsOf(summary);
  const { provenance } = summary;

  return (
    <>
      <PageHeader
        breadcrumbs={[
          { label: "Questionnaires", to: `/projects/${projectId}/questionnaires` },
          { label: title },
        ]}
        title={title}
        description={[
          `Run #${run.id}`,
          modelName,
          ...(run.finished_at ? [`finished ${formatDate(run.finished_at)}`] : []),
        ].join(" · ")}
      />
      <Callout>
        Scores are research estimates of traits in the authors&apos; posts, never a diagnosis.
      </Callout>
      <CardGrid columns="repeat(3, 1fr)">
        <StatCard
          label="Authors scored"
          value={summary.authors_by_outcome.scored}
          caption={describeUnscored(summary)}
        />
        {summary.populations.length > 0 &&
          groups.map((group) => (
            <StatCard
              key={group.label}
              label={`${group.label} · scored`}
              value={group.authors_by_outcome.scored}
              caption={describeUnscored(group)}
            />
          ))}
      </CardGrid>
      <Tabs value={tab} onChange={(_event, value: ResultsTab) => setTab(value)}>
        {TABS.map((label) => (
          <Tab key={label} label={label} value={label} />
        ))}
      </Tabs>
      {tab === "Scores" && (
        <>
          <SectionCard
            title="Mean score per trait"
            description={`On a scale from ${lowest} to ${highest}. Each author counts once, and only for the traits they have a score for.`}
          >
            <BarChart
              label="Mean score per trait"
              categories={summary.traits.map(({ name }) => capitalize(name))}
              series={groups.map(({ label, color, traits }) => ({
                label,
                color,
                values: traits.map(({ mean }) => mean),
              }))}
              min={lowest}
              max={highest}
            />
            <DataTable
              rows={summary.traits.flatMap(({ name }, index) =>
                groups.map(({ label, traits }): TraitRow => ({
                  id: `${name}/${label}`,
                  trait: capitalize(name),
                  group: label,
                  authors: traits[index].authors,
                  mean: traits[index].mean,
                  std: traits[index].std,
                })),
              )}
              columns={traitColumns}
            />
          </SectionCard>
          <SectionCard
            title="Answers per item"
            description={`How the LLM answered each item for the authors it scored, before reverse scoring. First ${Math.min(PREVIEW_ITEMS, summary.items.length)} of ${summary.items.length} items.`}
          >
            <AnswersPerItemChart
              scale={scale}
              groups={groups.map(({ label, items }) => ({
                label,
                items: items.slice(0, PREVIEW_ITEMS),
              }))}
            />
          </SectionCard>
        </>
      )}
      {tab === "Per item" && (
        <SectionCard
          title="Answers per item"
          description="How the LLM answered each item for the authors it scored, before reverse scoring."
        >
          <AnswersPerItemChart scale={scale} groups={groups} />
        </SectionCard>
      )}
      {tab === "Authors" && (
        <AuthorsTable
          projectId={projectId}
          runId={run.id}
          traits={summary.traits.map(({ name }) => name)}
          authorCount={summary.authors_total}
        />
      )}
      {tab === "Run details" && (
        <SectionCard
          title="Parameters"
          description="Saved with the run so the scores can be reproduced."
        >
          <KeyValueList
            items={[
              {
                label: "Questionnaire",
                value: `${questionnaireName} · version ${String(provenance.questionnaire_version)}`,
              },
              { label: "Dataset", value: datasetName },
              { label: "Posts per author", value: `The latest ${params.posts_per_author} at most` },
              { label: "LLM", value: modelName },
              { label: "Model revision", value: String(provenance.model_revision) },
              { label: "Prompt version", value: String(provenance.prompt_version) },
            ]}
          />
          <Box>
            <Button
              variant="outlined"
              component={Link}
              to={`/projects/${projectId}/runs/${run.id}`}
            >
              Open the run&apos;s page
            </Button>
          </Box>
        </SectionCard>
      )}
    </>
  );
}

/** A finished questionnaire run's scores and answers, compared between populations. */
export function QuestionnaireResultsPage() {
  const projectId = useProjectId();
  const runId = Number(useParams().runId);
  const { load, retry } = useLoad(["questionnaireResults", projectId, runId], () =>
    getQuestionnaireResults(projectId, runId),
  );

  // A run whose questionnaire changed since, or whose dataset was deleted, can never show
  // results, so the API's reason replaces the advice to retry.
  if (
    load.state === "error" &&
    load.error instanceof ApiError &&
    PERMANENT_ERRORS.includes(load.error.status)
  ) {
    return <ErrorState description={load.error.message} />;
  }
  return (
    <Loaded load={load} onRetry={retry} errorMessage="The results didn't load.">
      {({ run, summary, choices }) =>
        summary ? (
          <Results projectId={projectId} run={run} summary={summary} choices={choices} />
        ) : (
          <Navigate to={`/projects/${projectId}/runs/${runId}`} replace />
        )
      }
    </Loaded>
  );
}
