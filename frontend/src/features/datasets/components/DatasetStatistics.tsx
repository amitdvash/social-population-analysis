import { BarChart, CardGrid, SectionCard, StatCard } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount, formatPeriod } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { getDatasetStats, type DatasetOut, type DatasetStats } from "../api";
import {
  authorsPerPopulation,
  dateRange,
  formatBucket,
  postsOverTimeSeries,
} from "../datasetStats";

const sumOf = (counts: Record<string, number>) =>
  Object.values(counts).reduce((sum, count) => sum + count, 0);

const averageFormat = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

function CardsAndCharts({ dataset, stats }: { dataset: DatasetOut; stats: DatasetStats }) {
  const { report } = dataset;
  const range = dateRange(stats);
  const byPopulation = authorsPerPopulation(report);
  const unit = stats.period === "month" ? "month" : "year";

  return (
    <>
      <CardGrid columns="repeat(4, 1fr)">
        <StatCard
          label="Authors"
          value={report.authors_kept}
          caption={`${formatCount(sumOf(report.rejected_authors))} rejected on upload`}
        />
        <StatCard
          label="Posts"
          value={report.posts_kept}
          caption={`${formatCount(sumOf(report.rejected_posts))} rejected on upload`}
        />
        <StatCard label="Date range" value={range.span} caption={range.dates} />
        <StatCard
          label="Posts per author"
          value={averageFormat.format(report.posts_kept / report.authors_kept)}
          caption="On average"
        />
      </CardGrid>
      <SectionCard
        title={`Posts per ${unit}`}
        description={
          byPopulation
            ? `All posts in the dataset, by the ${unit} they were written and the population of their author.`
            : `All posts in the dataset, by the ${unit} they were written.`
        }
      >
        <BarChart
          label={`Posts per ${unit}`}
          layout="stacked"
          categories={stats.posts_over_time.map((item) => formatPeriod(item.start, stats.period))}
          series={postsOverTimeSeries(stats, report)}
        />
      </SectionCard>
      <CardGrid columns={byPopulation ? "1fr 1fr" : "1fr"}>
        <SectionCard
          title="Posts per author"
          description="How many authors wrote each number of posts."
        >
          <BarChart
            label="Authors by number of posts"
            categories={stats.posts_per_author.map(formatBucket)}
            series={[
              {
                label: "Authors",
                color: tokens.color.accent,
                values: stats.posts_per_author.map((bucket) => bucket.authors),
              },
            ]}
          />
        </SectionCard>
        {byPopulation && (
          <SectionCard
            title="Authors per population"
            description="From the population column chosen at upload."
          >
            <BarChart
              label="Authors per population"
              categories={byPopulation.categories}
              categoryColors={byPopulation.colors}
              series={[
                { label: "Authors", color: tokens.color.accent, values: byPopulation.values },
              ]}
            />
          </SectionCard>
        )}
      </CardGrid>
    </>
  );
}

/** One dataset's size, its dates and how its posts spread, as cards and charts. */
export function DatasetStatistics({ dataset }: { dataset: DatasetOut }) {
  const { load, retry } = useLoad(["datasetStats", dataset.project_id, dataset.id], () =>
    getDatasetStats(dataset.project_id, dataset.id),
  );
  return (
    <Loaded load={load} onRetry={retry} errorMessage="The charts didn't load.">
      {(stats) => <CardsAndCharts dataset={dataset} stats={stats} />}
    </Loaded>
  );
}
