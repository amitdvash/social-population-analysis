import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import LinearProgress from "@mui/material/LinearProgress";
import Typography from "@mui/material/Typography";
import { useEffect, useMemo, useState } from "react";

import { ApiError } from "../../../api/client";
import {
  CardGrid,
  ChartLegend,
  CheckboxField,
  EmptyState,
  ErrorState,
  LineChart,
  LoadingState,
  SectionCard,
  SelectField,
  TextInputField,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { DownloadFile } from "../../../shared/DownloadFile";
import { formatCount, formatPeriod, formatPeriodShort } from "../../../shared/format";
import { populationLabel } from "../../../shared/populations";
import { useLoad } from "../../../shared/useLoad";
import {
  getPopulationScoresOverTime,
  overTimeDownloadUrl,
  type OverTimeQuery,
  type PopulationPeriodScores,
  type PopulationScoresOverTime,
  type Resolution,
  type Weighting,
} from "../api";
import type { ChartSpec, Figure, SpecSeries } from "../figures/chartSpec";
import { detailsLine, weightingSubtitle } from "../figures/figureText";
import { stablePopulationSeries } from "../populationColors";
import {
  nextPeriodStart,
  overTimeFitsInExcel,
  periodCount,
  periodStartOf,
  periodsBetween,
  scaleTop,
  SCORE_VIEWS,
  scoreKeys,
  scoreLabel,
  type ScoreView,
} from "../scores";
import { DownloadFigure } from "./DownloadFigureDialog";

const RESOLUTIONS: { value: Resolution; label: string }[] = [
  { value: "day", label: "Day" },
  { value: "week", label: "Week" },
  { value: "month", label: "Month" },
  { value: "year", label: "Year" },
];
const DEFAULT_RESOLUTION: Resolution = "month";
// Past a year of days a chart's lines are too dense to follow, so a longer period is offered.
const MAX_READABLE_PERIODS = 366;
// Over ten years of days. From and To add empty periods to the axis only up to here: a year
// read while it is typed (0002) would add hundreds of thousands and freeze the page.
const MAX_AXIS_PERIODS = 4_000;
// So Resolution, From, To and Clear dates fit one row of the content area.
const CONTROL_WIDTH = 200;
// A date field reports each year it passes through while the year is typed (0002, 0020,
// 0202, 2026), and each read scans every post of the run, so dates apply after a pause.
const DATE_DELAY_MS = 500;

const ERRORS_BY_STATUS: Record<number, string> = {
  422: "The server didn't accept this resolution or these dates. Check From and To, then try again.",
  404: "This run is no longer in the project. Choose another run.",
  409: "This run hasn't finished yet. Its scores over time appear once it does.",
};

function errorMessage(error: unknown): string {
  return (
    (error instanceof ApiError && ERRORS_BY_STATUS[error.status]) ||
    "The scores over time didn't load. Check your connection and try again."
  );
}

const countOf = (count: number, unit: string) =>
  `${formatCount(count)} ${count === 1 ? unit : `${unit}s`}`;
const formatDay = (date: string) => formatPeriod(date, "day");

/** "9 Dec 2026 to 3 Jan 2027", "from 9 Dec 2026", "up to 3 Jan 2027" or "all dates". */
function rangeText({ from, to }: OverTimeQuery): string {
  if (from && to) return `${formatDay(from)} to ${formatDay(to)}`;
  if (from) return `from ${formatDay(from)}`;
  if (to) return `up to ${formatDay(to)}`;
  return "all dates";
}

function emptyTitle({ from, to }: OverTimeQuery): string {
  if (from && to) return `No posts between ${formatDay(from)} and ${formatDay(to)}`;
  if (from) return `No posts from ${formatDay(from)}`;
  if (to) return `No posts up to ${formatDay(to)}`;
  return "No posts in this run";
}

/** The UTC days of the run's first and last post, YYYY-MM-DD. */
export type PostDays = { first: string; last: string };

/** Whether `text` is a real day written YYYY-MM-DD, e.g. not 2026-02-30. */
function isIsoDay(text: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
  const day = new Date(`${text}T00:00:00Z`);
  return !Number.isNaN(day.getTime()) && day.toISOString().slice(0, 10) === text;
}

/** What is wrong with each date field, if anything: its form, the run's days, or the order. */
function dateErrors(from: string, to: string, days: PostDays): { from?: string; to?: string } {
  const errorOf = (text: string) => {
    if (!isIsoDay(text)) return "Enter a date as YYYY-MM-DD, e.g. 2026-03-01.";
    if (text < days.first || text > days.last) {
      return `Choose a date from ${formatDay(days.first)} to ${formatDay(days.last)}.`;
    }
    return undefined;
  };
  const errors = { from: errorOf(from), to: errorOf(to) };
  if (!errors.from && !errors.to && to < from) errors.to = "Choose a date on or after From.";
  return errors;
}

/**
 * The query of these dates, without a date that is the run's own first or last day, so the
 * whole run reads as it always has; null while a date is wrong.
 */
function queryOf(
  resolution: Resolution,
  weighting: Weighting,
  dates: { from: string; to: string },
  days: PostDays | null,
): OverTimeQuery | null {
  if (days === null) return { resolution, weighting };
  const errors = dateErrors(dates.from, dates.to, days);
  if (errors.from || errors.to) return null;
  return {
    resolution,
    from: dates.from === days.first ? undefined : dates.from,
    to: dates.to === days.last ? undefined : dates.to,
    weighting,
  };
}

function lastDayOf(start: string, resolution: Resolution): string {
  const next = new Date(nextPeriodStart(start, resolution));
  next.setUTCDate(next.getUTCDate() - 1);
  return next.toISOString().slice(0, 10);
}

/** "Week or Month" after Day: the next longer resolutions, or "" after Year. */
function longerResolutions(resolution: Resolution): string {
  const index = RESOLUTIONS.findIndex((option) => option.value === resolution);
  return RESOLUTIONS.slice(index + 1, index + 3)
    .map((option) => option.label)
    .join(" or ");
}

type Shown = { query: OverTimeQuery; data: PopulationScoresOverTime };

type ChartsProps = {
  projectId: number;
  runId: number;
  shown: Shown;
  view: ScoreView;
  /** The scores to chart, in the Overall bar chart's order; polarity is never charted. */
  keys: string[];
  /** The run's populations, in the order of their checkboxes. */
  populations: (string | null)[];
  /** The dataset's named populations, in the order that gives each its colour. */
  datasetOrder: string[];
  hasPopulations: boolean;
  weighting: Weighting;
  /** The run's first and last post day, which bound the dates; null for a run without posts. */
  postDays: PostDays | null;
  /** e.g. "Run #12 · covid_healthcare_workers", for a figure's details. */
  runLabel: string;
  isLoading: boolean;
};

function OverTimeCharts({
  projectId,
  runId,
  shown,
  view,
  keys,
  populations,
  datasetOrder,
  hasPopulations,
  postDays,
  runLabel,
  isLoading,
}: ChartsProps) {
  const [hidden, setHidden] = useState<(string | null)[]>([]);
  const { query, data } = shown;
  const items = data.items;
  const { resolution } = query;

  const chart = useMemo(() => {
    // From From to To when they are set, so empty periods at either end show as gaps too;
    // otherwise, or when that is too many periods, from the first period with posts to the last.
    const firstWithPosts = items[0].period_start;
    const lastWithPosts = items[items.length - 1].period_start;
    const first = query.from ? periodStartOf(query.from, resolution) : firstWithPosts;
    const last = query.to ? periodStartOf(query.to, resolution) : lastWithPosts;
    const periods =
      periodCount(first, last, resolution) <= MAX_AXIS_PERIODS
        ? periodsBetween(first, last, resolution)
        : periodsBetween(firstWithPosts, lastWithPosts, resolution);
    // Days and weeks name their year only when the chart spans more than one.
    const spansYears = periods[0].slice(0, 4) !== periods[periods.length - 1].slice(0, 4);
    const axisLabel = (period: string) =>
      spansYears && (resolution === "day" || resolution === "week")
        ? formatPeriod(period, "day")
        : formatPeriodShort(period, resolution);
    const rows = new Map<string | null, Map<string, PopulationPeriodScores>>();
    for (const item of items) {
      const byPeriod = rows.get(item.population) ?? new Map<string, PopulationPeriodScores>();
      byPeriod.set(item.period_start, item);
      rows.set(item.population, byPeriod);
    }
    // In the run's order, so the checkboxes match the Overall chart.
    const inData = populations.filter((population) => rows.has(population));
    const firstIsPartial = query.from !== undefined && query.from > periods[0];
    const lastIsPartial =
      query.to !== undefined && query.to < lastDayOf(periods[periods.length - 1], resolution);
    const titles = periods.map((period, index) => {
      const partial =
        (index === 0 && firstIsPartial) || (index === periods.length - 1 && lastIsPartial);
      return partial
        ? `${formatPeriod(period, resolution)} · partial`
        : formatPeriod(period, resolution);
    });
    const notes = new Map(
      inData.map((population) => [
        population,
        periods.map((period) => {
          const row = rows.get(population)?.get(period);
          return row
            ? `${countOf(row.author_count, "author")} · ${countOf(row.post_count, "post")}`
            : "no posts";
        }),
      ]),
    );
    const partial = [
      ...(firstIsPartial ? [periods[0]] : []),
      ...(lastIsPartial && periods.length > 1 ? [periods[periods.length - 1]] : []),
    ].map((period) => formatPeriod(period, resolution));
    return {
      periods,
      rows,
      inData,
      titles,
      notes,
      partial,
      categories: periods.map(axisLabel),
    };
  }, [items, populations, query, resolution]);

  const seriesOf = (population: string | null) =>
    stablePopulationSeries(population, datasetOrder, hasPopulations);
  const visible = chart.inData.filter((population) => !hidden.includes(population));
  // A loop, not Math.max(...scores): years of days can hold more scores than a call takes.
  const highest = items
    .filter((item) => visible.includes(item.population))
    .reduce(
      (most, item) =>
        keys.reduce((itemMost, key) => Math.max(itemMost, item.scores[key] ?? 0), most),
      0,
    );
  const top = scaleTop(highest);
  const linesOf = (key: string): SpecSeries[] =>
    visible.map((population) => ({
      ...seriesOf(population),
      values: chart.periods.map(
        (period) => chart.rows.get(population)?.get(period)?.scores[key] ?? null,
      ),
      notes: chart.notes.get(population),
    }));
  // What each chart draws, the same on screen and in a figure.
  const specs: ChartSpec[] = keys.map((key) => ({
    kind: "line",
    key,
    title: scoreLabel(key),
    categories: chart.categories,
    categoryTitles: chart.titles,
    series: linesOf(key),
    min: 0,
    max: top,
  }));
  const resolutionLabel = RESOLUTIONS.find((option) => option.value === resolution)?.label;
  const figureOf = (charts: ChartSpec[], withDetails: boolean): Figure => ({
    charts,
    legend: visible.map(seriesOf),
    subtitle: weightingSubtitle(data.weighting),
    notes: [
      "A gap means no posts in that period.",
      ...(chart.partial.length
        ? [`Partial periods, cut by the date range: ${chart.partial.join(", ")}.`]
        : []),
    ],
    details: withDetails
      ? detailsLine({
          run: runLabel,
          view: SCORE_VIEWS.find((option) => option.value === view)?.label ?? view,
          periods: `${resolutionLabel} periods, UTC, weeks from Monday`,
          range: `${formatDay(query.from ?? postDays?.first ?? chart.periods[0])} – ${formatDay(
            query.to ??
              postDays?.last ??
              lastDayOf(chart.periods[chart.periods.length - 1], resolution),
          )}`,
          weighting: data.weighting,
          aggregationVersion: data.aggregation_version,
        })
      : null,
  });

  const allScores = scoreKeys(items);
  const longer = longerResolutions(resolution);

  return (
    <>
      <Box
        role="group"
        aria-label="Populations"
        sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: tokens.space.md }}
      >
        <Typography variant="bodyStrong" component="span">
          Populations
        </Typography>
        {chart.inData.map((population) => (
          <CheckboxField
            key={populationLabel(population, hasPopulations)}
            label={populationLabel(population, hasPopulations)}
            checked={!hidden.includes(population)}
            onChange={(checked) =>
              setHidden((current) =>
                checked
                  ? current.filter((other) => other !== population)
                  : [...current, population],
              )
            }
          />
        ))}
      </Box>
      <SectionCard
        title="Scores over time"
        description={`${
          data.weighting === "post"
            ? "Each point is the mean score, from 0 to 1, of a population's posts in that period. Each post counts once, so authors with more posts weigh more."
            : "Each point is the mean score, from 0 to 1, of a population's authors who posted in that period. Each author counts once."
        } Periods are in UTC, and weeks start on Monday. A gap means no posts. All charts share one scale.${
          view === "ekman"
            ? " Compare a group between populations, not one group with another."
            : ""
        }`}
      >
        {isLoading && <LinearProgress aria-label="Loading the new periods" />}
        {visible.length === 0 ? (
          <Typography variant="body">Choose at least one population to show.</Typography>
        ) : (
          <>
            <ChartLegend series={visible.map(seriesOf)} />
            {chart.periods.length > MAX_READABLE_PERIODS && longer && (
              <Typography variant="small" sx={{ color: "text.secondary" }}>
                {formatCount(chart.periods.length)} {resolution}s on each chart. {longer} is easier
                to read.
              </Typography>
            )}
            <CardGrid columns="repeat(2, minmax(0, 1fr))">
              {specs.map((spec) => (
                <Box
                  key={spec.key}
                  sx={{ display: "flex", flexDirection: "column", gap: tokens.space.sm }}
                >
                  <Typography variant="bodyStrong" component="h3">
                    {spec.title}
                  </Typography>
                  <LineChart
                    label={spec.title}
                    categories={spec.categories}
                    categoryTitles={spec.categoryTitles}
                    series={spec.series}
                    min={spec.min}
                    max={spec.max}
                  />
                </Box>
              ))}
            </CardGrid>
          </>
        )}
        <Box
          sx={{
            display: "flex",
            flexDirection: "column",
            gap: tokens.space.md,
            pt: tokens.space.md,
            borderTop: 1,
            borderColor: tokens.color.surfaceSecondary,
          }}
        >
          {visible.length > 0 && (
            <DownloadFigure
              charts={specs}
              figureOf={figureOf}
              fileName={`job-${runId}-emotions-over-time-by-${resolution}-${data.weighting}-weighted`}
            />
          )}
          <DownloadFile
            title="Download this view"
            description={`Holds every score and every population, by ${resolution}, ${rangeText(query)}, not only what the charts show.`}
            name="scores over time"
            csvUrl={overTimeDownloadUrl(projectId, runId, query, "csv")}
            excelUrl={overTimeDownloadUrl(projectId, runId, query, "xlsx")}
            fitsInExcel={overTimeFitsInExcel(items.length, allScores)}
          />
        </Box>
      </SectionCard>
    </>
  );
}

type ScoresOverTimeProps = Omit<ChartsProps, "shown" | "isLoading">;

/**
 * Each population's scores per day, week, month or year, one chart per score. Only the
 * resolution and dates load data; the scores, emotions and populations shown filter it here.
 */
export function ScoresOverTime(props: ScoresOverTimeProps) {
  const { projectId, runId, weighting, postDays } = props;
  const [resolution, setResolution] = useState<Resolution>(DEFAULT_RESOLUTION);
  // The whole run by default.
  const [from, setFrom] = useState(postDays?.first ?? "");
  const [to, setTo] = useState(postDays?.last ?? "");
  // The dates the charts load with: the fields', once they stop changing.
  const [dates, setDates] = useState({ from, to });
  useEffect(() => {
    const timer = setTimeout(() => setDates({ from, to }), DATE_DELAY_MS);
    return () => clearTimeout(timer);
  }, [from, to]);
  const errors = postDays ? dateErrors(from, to, postDays) : {};
  const datesInvalid = Boolean(errors.from || errors.to);
  const query = useMemo(
    () => queryOf(resolution, weighting, dates, postDays),
    [resolution, weighting, dates, postDays],
  );

  const { load, retry } = useLoad(["emotionPopulationsOverTime", projectId, runId, query], () =>
    query ? getPopulationScoresOverTime(projectId, runId, query) : Promise.resolve(null),
  );
  // The charts on screen stay, under a loading line, until the next resolution or dates
  // arrive. Only the current query's answer is copied, so a late answer never replaces it.
  // The query is compared too, so the periods, titles and download links always follow the
  // query on screen even when two queries' answers are the same object.
  const [shown, setShown] = useState<Shown | null>(null);
  const answer = load.state === "done" ? load.data : null;
  if (query && answer && (shown?.query !== query || shown.data !== answer)) {
    setShown({ query, data: answer });
  }

  const allDates = { from: postDays?.first ?? "", to: postDays?.last ?? "" };
  function resetDates() {
    setFrom(allDates.from);
    setTo(allDates.to);
    setDates(allDates);
  }
  const resetDatesButton = (
    <Button variant="text" onClick={resetDates}>
      Reset to all dates
    </Button>
  );

  function content() {
    if (load.state === "error") {
      return <ErrorState description={errorMessage(load.error)} onRetry={retry} />;
    }
    if (shown === null) return <LoadingState />;
    if (shown.data.items.length === 0) {
      return (
        <EmptyState
          title={emptyTitle(shown.query)}
          description="Choose other dates, or reset them to see every period of the run."
          action={shown.query.from || shown.query.to ? resetDatesButton : undefined}
        />
      );
    }
    return <OverTimeCharts {...props} shown={shown} isLoading={load.state === "loading"} />;
  }

  return (
    <>
      <Box
        sx={{ display: "flex", flexWrap: "wrap", alignItems: "flex-start", gap: tokens.space.md }}
      >
        <Box sx={{ width: CONTROL_WIDTH, maxWidth: "100%" }}>
          <SelectField
            label="Resolution"
            value={resolution}
            onChange={(value) => setResolution(value as Resolution)}
            options={RESOLUTIONS}
          />
        </Box>
        {/* Text, not the browser's date input, so dates read the same in any system language. */}
        <Box sx={{ width: CONTROL_WIDTH, maxWidth: "100%" }}>
          <TextInputField
            label="From"
            value={from}
            onChange={setFrom}
            placeholder="YYYY-MM-DD"
            error={errors.from}
            disabled={postDays === null}
          />
        </Box>
        <Box sx={{ width: CONTROL_WIDTH, maxWidth: "100%" }}>
          <TextInputField
            label="To"
            value={to}
            onChange={setTo}
            placeholder="YYYY-MM-DD"
            error={errors.to}
            disabled={postDays === null}
          />
        </Box>
        {(from !== allDates.from || to !== allDates.to) && (
          // Level with the fields, below their labels: a label's line and its xs gap.
          <Box sx={{ mt: tokens.space.lg }}>{resetDatesButton}</Box>
        )}
      </Box>
      {postDays && (
        <Typography variant="small" sx={{ color: "text.secondary" }}>
          Run data: {formatDay(postDays.first)} – {formatDay(postDays.last)} (UTC)
        </Typography>
      )}
      {!datesInvalid && content()}
    </>
  );
}
