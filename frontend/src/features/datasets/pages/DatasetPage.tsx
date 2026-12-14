import { useParams } from "react-router";

import {
  BarChart,
  CardGrid,
  EmptyState,
  PageHeader,
  SectionCard,
  StatCard,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount, formatDate } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { getDatasetStats, listDatasets, type DatasetOut, type DatasetStats } from "../api";
import {
  authorsPerPopulation,
  dateRange,
  formatBucket,
  formatPeriod,
  postsOverTimeSeries,
} from "../datasetStats";

const sumOf = (counts: Record<string, number>) =>
  Object.values(counts).reduce((sum, count) => sum + count, 0);

const averageFormat = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

function DatasetBody({ dataset, stats }: { dataset: DatasetOut; stats: DatasetStats }) {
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
                color: tokens.color.heading,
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
                { label: "Authors", color: tokens.color.heading, values: byPopulation.values },
              ]}
            />
          </SectionCard>
        )}
      </CardGrid>
    </>
  );
}

/** One dataset before any analysis: its size, its dates and how its posts spread (FR-5). */
export function DatasetPage() {
  const projectId = useProjectId();
  const datasetId = Number(useParams().datasetId);
  // The list shares its key with the Datasets page, so opening a row needs no new request.
  const { load: datasetsLoad, retry: retryDatasets } = useLoad(["datasets", projectId], () =>
    listDatasets(projectId),
  );
  const { load: statsLoad, retry: retryStats } = useLoad(
    ["datasetStats", projectId, datasetId],
    () => getDatasetStats(projectId, datasetId),
  );

  return (
    <Loaded load={datasetsLoad} onRetry={retryDatasets} errorMessage="The dataset didn't load.">
      {(datasets) => {
        const dataset = datasets.find((candidate) => candidate.id === datasetId);
        const breadcrumbs = [
          { label: "Datasets", to: `/projects/${projectId}/datasets` },
          { label: dataset?.name ?? "Not found" },
        ];
        if (!dataset) {
          return (
            <>
              <PageHeader breadcrumbs={breadcrumbs} title="Dataset not found" />
              <EmptyState
                title="This dataset isn't in this project"
                description="It may have been deleted. Open one from the Datasets list."
              />
            </>
          );
        }
        return (
          <>
            <PageHeader
              breadcrumbs={breadcrumbs}
              title={dataset.name}
              description={`Uploaded ${formatDate(dataset.created_at)} by ${dataset.uploaded_by.full_name}`}
            />
            <Loaded load={statsLoad} onRetry={retryStats} errorMessage="The charts didn't load.">
              {(stats) => <DatasetBody dataset={dataset} stats={stats} />}
            </Loaded>
          </>
        );
      }}
    </Loaded>
  );
}
