import Button from "@mui/material/Button";
import type { GridColDef } from "@mui/x-data-grid";
import { Link, useNavigate } from "react-router";

import { DataTable, EmptyState, PageHeader, StrongCell } from "../../../design-system";
import { formatCount, formatDate } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { listDatasets, type DatasetOut } from "../api";

const columns: GridColDef<DatasetOut>[] = [
  {
    field: "name",
    headerName: "Name",
    flex: 1,
    renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
  },
  {
    field: "authors",
    headerName: "Authors",
    width: 140,
    valueGetter: (_value, row) => row.report.authors_kept,
    valueFormatter: formatCount,
  },
  {
    field: "posts",
    headerName: "Posts",
    width: 160,
    valueGetter: (_value, row) => row.report.posts_kept,
    valueFormatter: formatCount,
  },
  {
    field: "created_at",
    headerName: "Uploaded",
    width: 160,
    valueFormatter: (value: string) => formatDate(value),
  },
];

/** The project's datasets: a table, with the kit's loading, empty and error states. */
export function DatasetsPage() {
  const projectId = useProjectId();
  const navigate = useNavigate();
  const { load, retry } = useLoad(["datasets", projectId], () => listDatasets(projectId));

  return (
    <>
      <PageHeader
        title="Datasets"
        description="Posts and authors uploaded to this project."
        action={
          <Button variant="contained" component={Link} to="upload">
            Upload dataset
          </Button>
        }
      />
      <Loaded load={load} onRetry={retry} errorMessage="The datasets didn't load.">
        {(datasets) =>
          datasets.length === 0 ? (
            <EmptyState
              title="No datasets yet"
              description="Datasets added to this project will appear here."
            />
          ) : (
            <DataTable
              rows={datasets}
              columns={columns}
              onRowClick={({ row }) => navigate(String(row.id))}
            />
          )
        }
      </Loaded>
    </>
  );
}
