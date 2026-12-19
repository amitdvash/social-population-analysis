import Button from "@mui/material/Button";
import MuiLink from "@mui/material/Link";
import type { GridColDef } from "@mui/x-data-grid";
import { useMemo } from "react";
import { Link } from "react-router";

import {
  CardGrid,
  CellBox,
  DataTable,
  EmptyState,
  PageHeader,
  SectionCard,
  StatCard,
  StatusBadge,
  StrongCell,
} from "../../../design-system";
import { listDatasets, type DatasetOut } from "../../../shared/datasets";
import { formatCount, formatDate } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import {
  badgeFor,
  isActive,
  listRuns,
  percentDone,
  REFRESH_MS,
  type Run,
} from "../../../shared/runs";
import { useLoad } from "../../../shared/useLoad";
import { ANALYSES, type Analysis } from "../analyses";
import { listMembers, type Member, type Project } from "../api";
import { coverageRun } from "../coverage";
import { roleLabel, useProject } from "../project";

const COVERAGE_ROWS = 5;

const plural = (count: number, word: string) =>
  `${formatCount(count)} ${word}${count === 1 ? "" : "s"}`;

/**
 * "Owner: Noa Tal · 4 members · Created 12 Oct 2026 · Your role: Owner"; the owners and the
 * member count only once the members load.
 */
function describeProject(project: Project, members: Member[] | null): string {
  const parts = [];
  if (members) {
    const owners = members.filter((member) => member.role === "owner").map((m) => m.full_name);
    if (owners.length > 0) {
      parts.push(`${owners.length === 1 ? "Owner" : "Owners"}: ${owners.join(", ")}`);
    }
    parts.push(plural(members.length, "member"));
  }
  parts.push(
    `Created ${formatDate(project.created_at)}`,
    `Your role: ${roleLabel(project.my_role)}`,
  );
  return parts.join(" · ");
}

/** A run that is going or went wrong opens its own page; Done and Not run open the analysis. */
function CoverageCell({
  run,
  analysis,
  datasetId,
}: {
  run: Run | null;
  analysis: Analysis;
  datasetId: number;
}) {
  const analysisPage = `${analysis.page}?dataset=${datasetId}`;
  if (!run) {
    return (
      <MuiLink component={Link} to={analysisPage}>
        Not run
      </MuiLink>
    );
  }
  const badge = badgeFor(run.status);
  let label = badge.label;
  // Until the run knows its total, "0%" would look stuck, so the badge just says Running.
  if (run.status === "running" && run.progress.total) label = `Running · ${percentDone(run)}%`;
  if (run.status === "succeeded" && run.finished_at)
    label = `Done · ${formatDate(run.finished_at)}`;
  return (
    <MuiLink
      component={Link}
      to={run.status === "succeeded" ? analysisPage : `runs/${run.id}`}
      underline="none"
    >
      <StatusBadge status={badge.status} label={label} />
    </MuiLink>
  );
}

function CoverageTable({ datasets, runs }: { datasets: DatasetOut[]; runs: Run[] }) {
  // A new array makes DataGrid rebuild its columns, and runs refresh every few seconds.
  const columns = useMemo(
    (): GridColDef<DatasetOut>[] => [
      {
        field: "name",
        headerName: "Dataset",
        flex: 1,
        minWidth: 200,
        // Only the 5 newest are shown, so sorting them would look like sorting every dataset.
        sortable: false,
        renderCell: ({ row }) => (
          <MuiLink component={Link} to={`datasets/${row.id}`} underline="hover">
            <StrongCell>{row.name}</StrongCell>
          </MuiLink>
        ),
      },
      ...ANALYSES.map((analysis): GridColDef<DatasetOut> => ({
        field: analysis.jobType,
        headerName: analysis.label,
        width: 200,
        sortable: false,
        renderCell: ({ row }) => (
          <CellBox>
            <CoverageCell
              run={coverageRun(runs, analysis, row.id)}
              analysis={analysis}
              datasetId={row.id}
            />
          </CellBox>
        ),
      })),
    ],
    [runs],
  );

  return (
    <>
      <DataTable rows={datasets.slice(0, COVERAGE_ROWS)} columns={columns} hideFooter />
      {datasets.length > COVERAGE_ROWS && (
        <MuiLink component={Link} to="datasets">
          View all datasets
        </MuiLink>
      )}
    </>
  );
}

/** The project at a glance: what is in it and what has been analyzed. */
export function ProjectOverviewPage() {
  const project = useProject();
  const members = useLoad(["members", project.id], () => listMembers(project.id));
  const datasets = useLoad(["datasets", project.id], () => listDatasets(project.id));
  const runs = useLoad(["runs", project.id], () => listRuns(project.id), {
    refreshAfter: (all) => (all.some(isActive) ? REFRESH_MS : false),
  });

  return (
    <>
      <PageHeader
        title={project.name}
        description={describeProject(
          project,
          members.load.state === "done" ? members.load.data : null,
        )}
      />
      <Loaded
        load={datasets.load}
        onRetry={datasets.retry}
        errorMessage="The datasets didn't load."
      >
        {(datasetList) => {
          if (datasetList.length === 0) {
            return (
              <EmptyState
                title="Upload your first dataset"
                description="Add a dataset's authors and posts to this project, then run analyses on it and compare its populations."
                action={
                  <Button variant="contained" component={Link} to="datasets/upload">
                    Upload dataset
                  </Button>
                }
              />
            );
          }
          // An author in two datasets counts twice, hence "in N datasets" and not "unique".
          const inDatasets = `in ${plural(datasetList.length, "dataset")}`;
          const sum = (kept: (dataset: DatasetOut) => number) =>
            datasetList.reduce((total, dataset) => total + kept(dataset), 0);
          return (
            <>
              <CardGrid columns="repeat(3, 1fr)">
                <StatCard
                  label="Authors"
                  value={sum((dataset) => dataset.report.authors_kept)}
                  caption={inDatasets}
                />
                <StatCard
                  label="Posts"
                  value={sum((dataset) => dataset.report.posts_kept)}
                  caption={inDatasets}
                />
                {/* The coverage section shows the runs' loading and error states, once. */}
                {runs.load.state === "done" && (
                  <StatCard
                    label="Finished runs"
                    value={runs.load.data.filter((run) => run.status === "succeeded").length}
                    caption={`of ${plural(runs.load.data.length, "run")}`}
                  />
                )}
              </CardGrid>
              <SectionCard
                title="Analysis coverage"
                description="What has been run on each dataset. Open a cell for its results or its run."
              >
                <Loaded load={runs.load} onRetry={runs.retry} errorMessage="The runs didn't load.">
                  {(runList) => <CoverageTable datasets={datasetList} runs={runList} />}
                </Loaded>
              </SectionCard>
            </>
          );
        }}
      </Loaded>
    </>
  );
}
