import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import LinearProgress from "@mui/material/LinearProgress";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import { useId, useMemo, useState } from "react";
import { Navigate, useParams, useSearchParams } from "react-router";

import { ApiError } from "../../../api/client";
import {
  BarChart,
  Callout,
  CardGrid,
  ErrorState,
  LoadingState,
  PageHeader,
  SectionCard,
  SelectField,
  shownSeries,
  StatCard,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { listDatasets, type DatasetOut } from "../../../shared/datasets";
import type { PostDays } from "../../../shared/days";
import { formatCount, formatDate, formatPeriod } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { populationLabel } from "../../../shared/populations";
import { getRun, type Run } from "../../../shared/runs";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import {
  getPopulationScores,
  getPostDays,
  runDatasetId,
  type PopulationScoresList,
  type Weighting,
} from "../api";
import { AuthorsAndDownloads } from "../components/AuthorsAndDownloads";
import { ChooseEmotionsDialog } from "../components/ChooseEmotionsDialog";
import { DownloadFigure } from "../components/DownloadFigureDialog";
import { ScoresOverTime } from "../components/ScoresOverTime";
import {
  formatScore,
  seriesAxisTop,
  type ChartSpec,
  type Figure,
  type SpecSeries,
} from "../figures/chartSpec";
import { detailsLine, ESTIMATES_NOTE, weightingSubtitle } from "../figures/figureText";
import { datasetPopulations, stablePopulationSeries } from "../populationColors";
import {
  SCORE_VIEWS,
  WEIGHTINGS,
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
// The address's ?weighting=post; without it each author counts once.
const WEIGHTING_PARAM = "weighting";
const TABS = ["Over time", "Overall"] as const;
type ResultsTab = (typeof TABS)[number];

/** The models' short names, e.g. "multilingual-emotions-base", from the run's provenance. */
function modelNames(provenance: unknown): string[] {
  if (typeof provenance !== "object" || provenance === null || !("models" in provenance)) return [];
  const { models } = provenance;
  if (typeof models !== "object" || models === null) return [];
  return Object.keys(models).map((repository) => repository.split("/").pop() ?? repository);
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
  /** The run's first and last post day, which bound the dates; null for a run without posts. */
  postDays: PostDays | null;
  view: ScoreView;
  chosenEmotions: string[];
};

function Results({
  projectId,
  dataset,
  run,
  scores,
  postDays,
  view,
  chosenEmotions,
}: ResultsProps) {
  const [tab, setTab] = useState<ResultsTab>("Over time");
  // Overall loads its authors the first time it opens, not with the page.
  const [overallOpened, setOverallOpened] = useState(false);
  // The populations unticked in the Overall chart's legend, which its figure leaves out too.
  const [hiddenPopulations, setHiddenPopulations] = useState<ReadonlySet<string>>(new Set());
  const tabsId = useId();
  const tabId = (label: ResultsTab) => `${tabsId}-tab-${TABS.indexOf(label)}`;
  const panelId = (label: ResultsTab) => `${tabsId}-panel-${TABS.indexOf(label)}`;
  const populations = scores.items;
  // From the dataset, not the run: a run limited to the authors without a population
  // still shows them as "No population", and a population keeps its colour in every run.
  const datasetOrder = useMemo(() => datasetPopulations(dataset.report), [dataset.report]);
  const hasPopulations = datasetOrder.length > 0;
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
  const runLabel = `Run #${run.id} · ${dataset.name}`;
  const viewLabel = SCORE_VIEWS.find((option) => option.value === view)?.label ?? view;
  const bars: SpecSeries[] = populations.map((population) => ({
    ...stablePopulationSeries(population.population, datasetOrder, hasPopulations),
    // A missing score is no bar, not a bar at 0.
    values: chartScoreKeys.map((key) => population.scores[key] ?? null),
  }));
  const shownBars = shownSeries(bars, hiddenPopulations);
  // The figure's chart: the populations the screen shows, on the axis BarChart finds for them.
  const overall: ChartSpec = {
    kind: "bar",
    key: "overall",
    title: viewLabel,
    categories: chartScoreKeys.map(scoreLabel),
    categoryTitles: chartScoreKeys.map(scoreLabel),
    series: shownBars,
    min: 0,
    max: seriesAxisTop(shownBars, bars),
  };
  const overallFigure = (charts: ChartSpec[], withDetails: boolean): Figure => ({
    charts,
    legend: shownBars.map(({ label, color, pattern }) => ({ label, color, pattern })),
    subtitle: weightingSubtitle(scores.weighting),
    notes: [
      ...(postDays
        ? [
            `All posts, ${formatPeriod(postDays.first, "day")} – ${formatPeriod(postDays.last, "day")} (UTC).`,
          ]
        : []),
      ESTIMATES_NOTE,
    ],
    details: withDetails
      ? detailsLine({
          run: runLabel,
          view: viewLabel,
          aggregationVersion: scores.aggregation_version,
        })
      : null,
  });

  return (
    <>
      <Callout>
        Scores are research estimates of what a text expresses, never a diagnosis of its writer. The
        rules that average them per author and per population are provisional (version{" "}
        {scores.aggregation_version}).
      </Callout>
      <CardGrid columns="repeat(3, 1fr)">
        <StatCard label="Posts analyzed" value={scores.post_count} caption={dataset.name} />
        <StatCard
          label="Authors"
          value={populations.reduce((sum, population) => sum + population.author_count, 0)}
          caption={populations
            .map(
              (population) =>
                `${formatCount(population.author_count)} ${populationLabel(population.population, hasPopulations)}`,
            )
            .join(" · ")}
        />
        <StatCard label="Models" value={models.length} caption={models.join(" · ")} />
      </CardGrid>
      <Tabs
        value={tab}
        onChange={(_event, value: ResultsTab) => {
          setTab(value);
          if (value === "Overall") setOverallOpened(true);
        }}
      >
        {TABS.map((label) => (
          <Tab
            key={label}
            label={label}
            value={label}
            id={tabId(label)}
            // Overall's panel exists only once it has opened.
            aria-controls={label === "Overall" && !overallOpened ? undefined : panelId(label)}
          />
        ))}
      </Tabs>
      <TabPanel id={panelId("Over time")} tabId={tabId("Over time")} hidden={tab !== "Over time"}>
        <ScoresOverTime
          key={run.id}
          projectId={projectId}
          runId={run.id}
          view={view}
          keys={chartScoreKeys}
          populations={populationOrder}
          datasetOrder={datasetOrder}
          hasPopulations={hasPopulations}
          weighting={scores.weighting}
          postDays={postDays}
          runLabel={runLabel}
        />
      </TabPanel>
      {overallOpened && (
        <TabPanel id={panelId("Overall")} tabId={tabId("Overall")} hidden={tab !== "Overall"}>
          <SectionCard
            title="Scores by population"
            description={`${
              scores.weighting === "post"
                ? "Each bar is the mean score of a population's posts, each counted once, so authors with more posts weigh more."
                : "Each bar is the mean score of a population's authors, each counted once."
            } Scores run from 0 to 1; the axis ends just above the highest bar shown.${
              view === "ekman"
                ? " Compare a group between populations, not one group with another."
                : ""
            }`}
          >
            <BarChart
              label="Mean scores by population"
              categories={overall.categories}
              series={bars}
              min={overall.min}
              valueFormat={formatScore}
              rotateLabels
              hidden={hiddenPopulations}
              onHiddenChange={setHiddenPopulations}
            />
            <DownloadFigure
              charts={[overall]}
              figureOf={overallFigure}
              description="The chart as it is on screen, in one file."
              fileName={`job-${run.id}-emotions-overall-${scores.weighting}-weighted`}
            />
          </SectionCard>
          <AuthorsAndDownloads
            key={run.id}
            projectId={projectId}
            runId={run.id}
            keys={tableScoreKeys}
            scoreKeys={scoreKeys(populations)}
            postCount={scores.post_count}
            populationCount={populations.length}
            hasPopulations={hasPopulations}
            weighting={scores.weighting}
          />
        </TabPanel>
      )}
    </>
  );
}

type RunResultsProps = { projectId: number; run: Run; dataset: DatasetOut };

/** The page of a succeeded run: its header, the choice of scores, and the results. */
function RunResults({ projectId, run, dataset }: RunResultsProps) {
  const [view, setView] = useState<ScoreView>("emotions");
  const [emotionChoice, setEmotionChoice] = useState<string[] | null>(null);
  const [isChoosingEmotions, setIsChoosingEmotions] = useState(false);
  const [searchParams, setSearchParams] = useSearchParams();
  const weighting: Weighting = searchParams.get(WEIGHTING_PARAM) === "post" ? "post" : "author";
  const populations = useLoad(["emotionPopulations", projectId, run.id, weighting], () =>
    getPopulationScores(projectId, run.id, weighting),
  );
  // Once per run, not per weighting: reading them scans every post.
  const postDaysLoad = useLoad(["emotionPostDays", projectId, run.id], () =>
    getPostDays(projectId, run.id),
  );
  const { first_post_day: first, last_post_day: last } =
    postDaysLoad.load.state === "done"
      ? postDaysLoad.load.data
      : { first_post_day: null, last_post_day: null };
  const postDays = useMemo(() => (first && last ? { first, last } : null), [first, last]);
  // The results on screen stay, with their tab, resolution and dates, while the other
  // weighting loads; only the current weighting's answer replaces them.
  const [scores, setScores] = useState<PopulationScoresList | null>(null);
  if (populations.load.state === "done" && populations.load.data !== scores) {
    setScores(populations.load.data);
  }

  function chooseWeighting(value: Weighting) {
    setSearchParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (value === "post") next.set(WEIGHTING_PARAM, value);
        else next.delete(WEIGHTING_PARAM);
        return next;
      },
      { replace: true },
    );
  }
  const chosenEmotions = useMemo(
    () => emotionChoice ?? (scores ? defaultEmotions(scores.items) : []),
    [emotionChoice, scores],
  );

  return (
    <>
      <PageHeader
        breadcrumbs={[
          { label: "Emotions", to: `/projects/${projectId}/emotions` },
          { label: `${dataset.name} · Run #${run.id}` },
        ]}
        title={dataset.name}
        description={[
          `Run #${run.id}`,
          ...(run.finished_at ? [`finished ${formatDate(run.finished_at)}`] : []),
        ].join(" · ")}
      />
      <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: tokens.space.md }}>
        <Box sx={{ width: FILTER_WIDTH, maxWidth: "100%" }}>
          <SelectField
            label="Scores"
            value={view}
            onChange={(value) => setView(value as ScoreView)}
            options={SCORE_VIEWS}
            helperText={SCORE_VIEWS.find((option) => option.value === view)?.description}
          />
        </Box>
        <Box sx={{ width: FILTER_WIDTH, maxWidth: "100%" }}>
          <SelectField
            label="Weighting"
            value={weighting}
            onChange={(value) => chooseWeighting(value as Weighting)}
            options={WEIGHTINGS}
            helperText={WEIGHTINGS.find((option) => option.value === weighting)?.description}
          />
        </Box>
        {view === "emotions" && scores && (
          <Button variant="outlined" onClick={() => setIsChoosingEmotions(true)}>
            Choose emotions · {chosenEmotions.length} shown
          </Button>
        )}
      </Box>
      {scores === null || populations.load.state === "error" ? (
        <Loaded
          load={populations.load}
          onRetry={populations.retry}
          errorMessage="The emotion scores didn't load."
        >
          {() => null}
        </Loaded>
      ) : postDaysLoad.load.state !== "done" ? (
        <Loaded
          load={postDaysLoad.load}
          onRetry={postDaysLoad.retry}
          errorMessage="The run's dates didn't load."
        >
          {() => null}
        </Loaded>
      ) : (
        <>
          {populations.load.state === "loading" && (
            <LinearProgress aria-label="Loading the scores with the other weighting" />
          )}
          <Results
            projectId={projectId}
            dataset={dataset}
            run={run}
            scores={scores}
            postDays={postDays}
            view={view}
            chosenEmotions={chosenEmotions}
          />
        </>
      )}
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
    </>
  );
}

/** A run's id in the address that is not an emotions run of this project. */
function RunNotFound({ runId }: { runId: number }) {
  return (
    <ErrorState
      title="Run not found"
      description={`This project has no emotion run #${runId}. Open one from the list on Emotions.`}
    />
  );
}

/** Emotion and sentiment scores per author and per population, for one succeeded run. */
export function EmotionResultsPage() {
  const projectId = useProjectId();
  const runId = Number(useParams().runId);
  const run = useLoad(["run", projectId, runId], () => getRun(projectId, runId));
  const datasets = useLoad(["datasets", projectId], () => listDatasets(projectId));

  if (
    run.load.state === "error" &&
    run.load.error instanceof ApiError &&
    run.load.error.status === 404
  ) {
    return <RunNotFound runId={runId} />;
  }
  return (
    <Loaded load={run.load} onRetry={run.retry} errorMessage="The run didn't load.">
      {(loadedRun) => {
        if (loadedRun.type !== "emotions") return <RunNotFound runId={runId} />;
        // Until it succeeds a run has no scores, and its own page shows how it is going. A
        // copy cached while it ran must not send away a run that has since succeeded.
        if (loadedRun.status !== "succeeded") {
          return run.isFetching ? (
            <LoadingState />
          ) : (
            <Navigate to={`/projects/${projectId}/runs/${runId}`} replace />
          );
        }
        return (
          <Loaded
            load={datasets.load}
            onRetry={datasets.retry}
            errorMessage="The run's dataset didn't load."
          >
            {(loadedDatasets) => {
              const dataset = loadedDatasets.find(
                (candidate) => candidate.id === runDatasetId(loadedRun),
              );
              return dataset ? (
                <RunResults projectId={projectId} run={loadedRun} dataset={dataset} />
              ) : (
                <ErrorState
                  title="Dataset deleted"
                  description={`The dataset of run #${runId} is no longer in this project, so its scores can't be shown.`}
                />
              );
            }}
          </Loaded>
        );
      }}
    </Loaded>
  );
}
