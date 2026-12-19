import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import MuiLink from "@mui/material/Link";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import { useId, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { ApiError } from "../../../api/client";
import {
  BarChart,
  Callout,
  CardGrid,
  EmptyState,
  FormDialog,
  PageHeader,
  SectionCard,
  SelectField,
  StatCard,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { listDatasets, type DatasetOut } from "../../../shared/datasets";
import { formatCount, formatDate } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { NO_POPULATION, populationColor } from "../../../shared/populations";
import { isActive, REFRESH_MS, runDatasetId, type Run } from "../../../shared/runs";
import { useLoad, useReloadAfterChange } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import {
  getPopulationScores,
  listEmotionRuns,
  startEmotionRun,
  type PopulationScoresList,
} from "../api";
import { AuthorsAndDownloads } from "../components/AuthorsAndDownloads";
import { ChooseEmotionsDialog } from "../components/ChooseEmotionsDialog";
import { ScoresOverTime } from "../components/ScoresOverTime";
import {
  SCORE_VIEWS,
  chartKeys,
  defaultEmotions,
  emotionKeys,
  scoreKeys,
  scoreLabel,
  tableKeys,
  type ScoreView,
} from "../scores";

// The filter dropdowns' width in the Figma screen.
const FILTER_WIDTH = 320;
const TABS = ["Overall", "Over time"] as const;
type ResultsTab = (typeof TABS)[number];
const runLabel = (run: Run) =>
  run.finished_at ? `Run #${run.id} · ${formatDate(run.finished_at)}` : `Run #${run.id}`;

/** The models' short names, e.g. "multilingual-emotions-base", from the run's provenance. */
function modelNames(provenance: unknown): string[] {
  if (typeof provenance !== "object" || provenance === null || !("models" in provenance)) return [];
  const { models } = provenance;
  if (typeof models !== "object" || models === null) return [];
  return Object.keys(models).map((repository) => repository.split("/").pop() ?? repository);
}

const RUN_ERRORS: Record<string, string> = {
  active_job_limit_reached:
    "Too many runs are active in this project. Wait for one to finish on Runs, then try again.",
  queue_unavailable: "The server can't take a new run right now. Try again in a few minutes.",
  dataset_not_found:
    "This dataset is no longer in the project. Close this dialog and choose another.",
};

function runErrorMessage(error: unknown): string {
  return (
    (error instanceof ApiError && RUN_ERRORS[error.code]) ||
    "The run wasn't started. Check your connection and try again."
  );
}

function RunLink({ projectId, run }: { projectId: number; run: Run }) {
  return (
    <MuiLink component={Link} to={`/projects/${projectId}/runs/${run.id}`} color="inherit">
      View run
    </MuiLink>
  );
}

type TabPanelProps = { id: string; tabId: string; hidden: boolean; children: React.ReactNode };

/** A tab's content. A hidden one stays mounted, so it keeps its page, resolution and dates. */
function TabPanel({ id, tabId, hidden, children }: TabPanelProps) {
  return (
    <Box
      role="tabpanel"
      id={id}
      aria-labelledby={tabId}
      hidden={hidden}
      sx={{
        display: "flex",
        flexDirection: "column",
        gap: tokens.space.lg,
        "&[hidden]": { display: "none" },
      }}
    >
      {children}
    </Box>
  );
}

type ResultsProps = {
  projectId: number;
  dataset: DatasetOut;
  run: Run;
  scores: PopulationScoresList;
  view: ScoreView;
  chosenEmotions: string[];
};

function Results({ projectId, dataset, run, scores, view, chosenEmotions }: ResultsProps) {
  const [tab, setTab] = useState<ResultsTab>("Overall");
  // Over time loads its data the first time it opens, not with the page.
  const [overTimeOpened, setOverTimeOpened] = useState(false);
  const tabsId = useId();
  const tabId = (label: ResultsTab) => `${tabsId}-tab-${TABS.indexOf(label)}`;
  const panelId = (label: ResultsTab) => `${tabsId}-panel-${TABS.indexOf(label)}`;
  const populations = scores.items;
  const named = populations.filter((population) => population.population !== null);
  const populationOrder = useMemo(
    () => populations.map((population) => population.population),
    [populations],
  );
  const chartScoreKeys = useMemo(
    () => chartKeys(view, chosenEmotions, populations),
    [view, chosenEmotions, populations],
  );
  const tableScoreKeys = useMemo(
    () => tableKeys(view, chosenEmotions, populations),
    [view, chosenEmotions, populations],
  );
  const models = modelNames(scores.provenance);

  return (
    <>
      <Callout>
        Scores are research estimates of what a text expresses, never a diagnosis of its writer. The
        rules that average them per author and per population are provisional (version{" "}
        {scores.aggregation_version}).
      </Callout>
      <CardGrid columns="repeat(3, 1fr)">
        <StatCard
          label="Posts in dataset"
          value={dataset.report.posts_kept}
          caption={dataset.name}
        />
        <StatCard
          label="Authors"
          value={populations.reduce((sum, population) => sum + population.author_count, 0)}
          caption={populations
            .map(
              (population) =>
                `${formatCount(population.author_count)} ${population.population ?? NO_POPULATION}`,
            )
            .join(" · ")}
        />
        <StatCard label="Models" value={models.length} caption={models.join(" · ")} />
      </CardGrid>
      <Tabs
        value={tab}
        onChange={(_event, value: ResultsTab) => {
          setTab(value);
          if (value === "Over time") setOverTimeOpened(true);
        }}
      >
        {TABS.map((label) => (
          <Tab
            key={label}
            label={label}
            value={label}
            id={tabId(label)}
            // Over time's panel exists only once it has opened.
            aria-controls={label === "Over time" && !overTimeOpened ? undefined : panelId(label)}
          />
        ))}
      </Tabs>
      <TabPanel id={panelId("Overall")} tabId={tabId("Overall")} hidden={tab !== "Overall"}>
        <SectionCard
          title="Scores by population"
          description={`Each bar is the mean score, from 0 to 1, of a population's authors. Each author counts once.${
            view === "ekman"
              ? " Compare a group between populations, not one group with another."
              : ""
          }`}
        >
          <BarChart
            label="Mean scores by population"
            categories={chartScoreKeys.map(scoreLabel)}
            series={populations.map((population) => ({
              label: population.population ?? NO_POPULATION,
              color: populationColor(population.population, named.indexOf(population)),
              values: chartScoreKeys.map((key) => population.scores[key] ?? 0),
            }))}
            min={0}
            max={1}
          />
        </SectionCard>
        <AuthorsAndDownloads
          key={run.id}
          projectId={projectId}
          runId={run.id}
          keys={tableScoreKeys}
          scoreKeys={scoreKeys(populations)}
          postCount={dataset.report.posts_kept}
          populationCount={populations.length}
        />
      </TabPanel>
      {overTimeOpened && (
        <TabPanel id={panelId("Over time")} tabId={tabId("Over time")} hidden={tab !== "Over time"}>
          <ScoresOverTime
            key={run.id}
            projectId={projectId}
            runId={run.id}
            view={view}
            keys={chartScoreKeys}
            populations={populationOrder}
          />
        </TabPanel>
      )}
    </>
  );
}

/** Emotion and sentiment scores per author and per population, for one run of one dataset. */
export function EmotionsPage() {
  const projectId = useProjectId();
  const navigate = useNavigate();
  const reloadAfterChange = useReloadAfterChange();
  // The chosen dataset lives in the address (?dataset=<id>), so Overview can link to it and a
  // reload keeps it; an id that isn't in the project falls back to the newest.
  const [searchParams, setSearchParams] = useSearchParams();
  const datasetChoice = Number(searchParams.get("dataset")) || null;
  const setDatasetChoice = (datasetId: number) =>
    setSearchParams({ dataset: String(datasetId) }, { replace: true });
  const [runChoice, setRunChoice] = useState<number | null>(null);
  const [view, setView] = useState<ScoreView>("emotions");
  const [emotionChoice, setEmotionChoice] = useState<string[] | null>(null);
  const [isChoosingEmotions, setIsChoosingEmotions] = useState(false);
  const [isRunDialogOpen, setIsRunDialogOpen] = useState(false);
  const [runDialogDatasetId, setRunDialogDatasetId] = useState("");
  const [runError, setRunError] = useState("");

  const datasets = useLoad(["datasets", projectId], () => listDatasets(projectId));
  const datasetList = datasets.load.state === "done" ? datasets.load.data : [];
  const dataset = datasetList.find((candidate) => candidate.id === datasetChoice) ?? datasetList[0];

  const datasetRunsOf = (runs: Run[]) =>
    runs.filter((candidate) => dataset && runDatasetId(candidate) === dataset.id);
  const runs = useLoad(["emotionRuns", projectId], () => listEmotionRuns(projectId), {
    refreshAfter: (all) => (datasetRunsOf(all).some(isActive) ? REFRESH_MS : false),
  });
  const datasetRuns = runs.load.state === "done" ? datasetRunsOf(runs.load.data) : [];
  const newestRun = datasetRuns[0];
  const succeededRuns = datasetRuns.filter((candidate) => candidate.status === "succeeded");
  const run = succeededRuns.find((candidate) => candidate.id === runChoice) ?? succeededRuns[0];

  const populations = useLoad(["emotionPopulations", projectId, run?.id], () =>
    run ? getPopulationScores(projectId, run.id) : Promise.resolve(null),
  );
  const scores = populations.load.state === "done" ? populations.load.data : null;
  const chosenEmotions = useMemo(
    () => emotionChoice ?? (scores ? defaultEmotions(scores.items) : []),
    [emotionChoice, scores],
  );

  function openRunDialog() {
    setRunDialogDatasetId(dataset ? String(dataset.id) : "");
    setRunError("");
    setIsRunDialogOpen(true);
  }

  async function startRun() {
    try {
      const started = await startEmotionRun(projectId, Number(runDialogDatasetId));
      navigate(`/projects/${projectId}/runs/${started.id}`);
      // The run page and the menu's count need fresh data; this page is already left.
      void reloadAfterChange();
    } catch (error) {
      setRunError(runErrorMessage(error));
    }
  }

  const runButton = (
    <Button variant="contained" onClick={openRunDialog}>
      Run emotion analysis
    </Button>
  );

  return (
    <>
      <PageHeader
        title="Emotions"
        description="Emotion and sentiment scores per author and per population."
        action={runButton}
      />
      <Loaded
        load={datasets.load}
        onRetry={datasets.retry}
        errorMessage="The datasets didn't load."
      >
        {() =>
          !dataset ? (
            <EmptyState
              title="No datasets yet"
              description="Upload a dataset to this project, then run emotion analysis on it."
            />
          ) : (
            <Loaded load={runs.load} onRetry={runs.retry} errorMessage="The runs didn't load.">
              {() => (
                <>
                  <Box
                    sx={{
                      display: "flex",
                      flexWrap: "wrap",
                      alignItems: "flex-end",
                      gap: tokens.space.md,
                    }}
                  >
                    <Box sx={{ width: FILTER_WIDTH, maxWidth: "100%" }}>
                      <SelectField
                        label="Dataset"
                        value={String(dataset.id)}
                        onChange={(value) => {
                          setDatasetChoice(Number(value));
                          setRunChoice(null);
                        }}
                        options={datasetList.map((candidate) => ({
                          value: String(candidate.id),
                          label: candidate.name,
                        }))}
                      />
                    </Box>
                    {run && (
                      <Box sx={{ width: FILTER_WIDTH, maxWidth: "100%" }}>
                        <SelectField
                          label="Run"
                          value={String(run.id)}
                          onChange={(value) => setRunChoice(Number(value))}
                          options={succeededRuns.map((candidate) => ({
                            value: String(candidate.id),
                            label: runLabel(candidate),
                          }))}
                        />
                      </Box>
                    )}
                    <Box sx={{ width: FILTER_WIDTH, maxWidth: "100%" }}>
                      <SelectField
                        label="Scores"
                        value={view}
                        onChange={(value) => setView(value as ScoreView)}
                        options={SCORE_VIEWS}
                      />
                    </Box>
                    {view === "emotions" && scores && (
                      <Button variant="outlined" onClick={() => setIsChoosingEmotions(true)}>
                        Choose emotions · {chosenEmotions.length} shown
                      </Button>
                    )}
                  </Box>
                  {newestRun && isActive(newestRun) && (
                    <Callout>
                      Emotion analysis is running on this dataset.{" "}
                      <RunLink projectId={projectId} run={newestRun} />
                    </Callout>
                  )}
                  {newestRun &&
                    (newestRun.status === "failed" || newestRun.status === "interrupted") && (
                      <Callout tone="warning">
                        The latest emotion analysis on this dataset didn't finish.{" "}
                        {newestRun.error?.message ??
                          "It was interrupted. Open the run to resume it."}{" "}
                        <RunLink projectId={projectId} run={newestRun} />
                      </Callout>
                    )}
                  {run ? (
                    <Loaded
                      load={populations.load}
                      onRetry={populations.retry}
                      errorMessage="The emotion scores didn't load."
                    >
                      {(data) =>
                        data && (
                          <Results
                            projectId={projectId}
                            dataset={dataset}
                            run={run}
                            scores={data}
                            view={view}
                            chosenEmotions={chosenEmotions}
                          />
                        )
                      }
                    </Loaded>
                  ) : newestRun && isActive(newestRun) ? (
                    <EmptyState
                      title="Scores will appear when the run finishes"
                      description="Emotion analysis is running on this dataset. This page updates on its own."
                    />
                  ) : (
                    <EmptyState
                      title="No emotion scores for this dataset yet"
                      description="Run emotion analysis to score its posts. It runs in the background on the server."
                      action={runButton}
                    />
                  )}
                </>
              )}
            </Loaded>
          )
        }
      </Loaded>
      {isChoosingEmotions && (
        <ChooseEmotionsDialog
          emotions={scores ? emotionKeys(scores.items) : []}
          chosen={chosenEmotions}
          onConfirm={(chosen) => {
            setEmotionChoice(chosen);
            setIsChoosingEmotions(false);
          }}
          onCancel={() => setIsChoosingEmotions(false)}
        />
      )}
      <FormDialog
        open={isRunDialogOpen}
        title="Run emotion analysis"
        description="Scores every post with a sentiment model and an emotion model, then averages the scores per author and per population. It runs in the background."
        confirmLabel="Start run"
        confirmDisabled={runDialogDatasetId === ""}
        onConfirm={startRun}
        onCancel={() => setIsRunDialogOpen(false)}
      >
        <SelectField
          label="Dataset"
          placeholder="Choose a dataset"
          value={runDialogDatasetId}
          onChange={(value) => {
            setRunDialogDatasetId(value);
            setRunError("");
          }}
          error={runError}
          options={datasetList.map((candidate) => ({
            value: String(candidate.id),
            label: `${candidate.name} · ${formatCount(candidate.report.posts_kept)} posts`,
          }))}
        />
        <Callout tone="success">
          Runs on the university server. Posts do not leave the server, and there is no cost.
        </Callout>
      </FormDialog>
    </>
  );
}
