import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import type { GridColDef } from "@mui/x-data-grid";
import { Link } from "react-router";

import {
  CellBox,
  DataTable,
  PageHeader,
  SectionCard,
  StatCard,
  StatusBadge,
  StrongCell,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount, formatDate, formatStarted } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { getProjectOverview, type ProjectOverview } from "../api";

type RecentRun = ProjectOverview["recent_runs"][number];
type OverviewDataset = ProjectOverview["datasets"][number];

const runColumns: GridColDef<RecentRun>[] = [
  {
    field: "name",
    headerName: "Run",
    flex: 1,
    renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
  },
  {
    field: "status",
    headerName: "Status",
    width: 150,
    renderCell: ({ row }) => (
      <CellBox>
        <StatusBadge status={row.status} />
      </CellBox>
    ),
  },
  {
    field: "started_at",
    headerName: "Started",
    width: 120,
    valueFormatter: (value: string) => formatStarted(value),
  },
];

const datasetColumns: GridColDef<OverviewDataset>[] = [
  {
    field: "name",
    headerName: "Name",
    flex: 1,
    renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
  },
  {
    field: "authors",
    headerName: "Authors",
    width: 100,
    align: "right",
    headerAlign: "right",
    valueFormatter: formatCount,
  },
  {
    field: "posts",
    headerName: "Posts",
    width: 110,
    align: "right",
    headerAlign: "right",
    valueFormatter: formatCount,
  },
];

/** The project at a glance: counts, recent runs and datasets. */
export function ProjectOverviewPage() {
  const projectId = useProjectId();
  const { load, retry } = useLoad(["projectOverview", projectId], () =>
    getProjectOverview(projectId),
  );

  return (
    <Loaded load={load} onRetry={retry} errorMessage="The project didn't load.">
      {(overview) => (
        <>
          <PageHeader
            title={overview.project.name}
            description={`Owner: ${overview.project.owner_name} · ${overview.project.member_count} members · created ${formatDate(overview.project.created_at)}`}
            action={
              <Button variant="outlined" component={Link} to="datasets/upload">
                Upload dataset
              </Button>
            }
          />
          <Box
            sx={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: tokens.space.md }}
          >
            <StatCard
              label="Datasets"
              value={overview.datasets.length}
              caption={`${formatCount(overview.author_count)} authors in total`}
            />
            <StatCard
              label="Runs"
              value={overview.run_count}
              caption={`${overview.running_count} running now`}
            />
            <StatCard
              label="Questionnaires used"
              value={overview.questionnaires_used.length}
              caption={overview.questionnaires_used.join(", ")}
            />
          </Box>
          <Box
            sx={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: tokens.space.md }}
          >
            <SectionCard title="Recent runs">
              <DataTable rows={overview.recent_runs} columns={runColumns} hideFooter />
            </SectionCard>
            <SectionCard title="Datasets">
              <DataTable rows={overview.datasets} columns={datasetColumns} hideFooter />
            </SectionCard>
          </Box>
        </>
      )}
    </Loaded>
  );
}
