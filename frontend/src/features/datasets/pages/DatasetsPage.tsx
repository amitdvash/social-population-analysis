import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { useEffect, useState } from "react";
import { Link } from "react-router";

import {
  DataTable,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  StatusBadge,
} from "../../../design-system";
import { listDatasets, type Dataset } from "../api";

type Load = { state: "loading" } | { state: "error" } | { state: "done"; datasets: Dataset[] };

const dateFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  // uploadedAt is a date without a time: read as UTC, so show it as UTC, not shifted.
  timeZone: "UTC",
});
const formatCount = (count: number | null) =>
  count === null ? "—" : count.toLocaleString("en-US");

function DatasetStatus({ dataset }: { dataset: Dataset }) {
  if (dataset.status === "uploading") {
    return <StatusBadge status="running" label="Uploading" />;
  }
  if (dataset.status === "failed") {
    return <StatusBadge status="failed" />;
  }
  if (dataset.skippedRows > 0) {
    return (
      <StatusBadge status="doneWithSkipped" label={`Ready · ${dataset.skippedRows} skipped`} />
    );
  }
  return <StatusBadge status="done" label="Ready" />;
}

const columns: GridColDef<Dataset>[] = [
  {
    field: "name",
    headerName: "Name",
    flex: 1,
    renderCell: ({ value }) => (
      <Typography
        variant="bodyStrong"
        sx={{ display: "flex", alignItems: "center", height: "100%" }}
      >
        {value}
      </Typography>
    ),
  },
  {
    field: "authorCount",
    headerName: "Authors",
    width: 140,
    valueFormatter: formatCount,
  },
  {
    field: "postCount",
    headerName: "Posts",
    width: 160,
    valueFormatter: formatCount,
  },
  {
    field: "uploadedAt",
    headerName: "Uploaded",
    width: 160,
    valueFormatter: (value: string) => dateFormat.format(new Date(value)),
  },
  {
    field: "status",
    headerName: "Status",
    width: 200,
    sortable: false,
    renderCell: ({ row }) => <DatasetStatus dataset={row} />,
  },
];

/** The project's datasets: a table, with the kit's loading, empty and error states. */
export function DatasetsPage() {
  const [load, setLoad] = useState<Load>({ state: "loading" });

  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    // A newer load (or leaving the page) makes this response stale.
    let isStale = false;
    listDatasets().then(
      (datasets) => !isStale && setLoad({ state: "done", datasets }),
      () => !isStale && setLoad({ state: "error" }),
    );
    return () => {
      isStale = true;
    };
  }, [attempt]);

  function retry() {
    setLoad({ state: "loading" });
    setAttempt((previous) => previous + 1);
  }

  return (
    <>
      <PageHeader
        title="Datasets"
        description="Posts and authors uploaded to this project."
        action={
          <Button variant="contained" component={Link} to="/datasets/upload">
            Upload dataset
          </Button>
        }
      />
      <div>
        {load.state === "loading" && <LoadingState variant="table" />}
        {load.state === "error" && (
          <ErrorState
            description="The datasets didn't load. Check your connection and try again."
            onRetry={retry}
          />
        )}
        {load.state === "done" && load.datasets.length === 0 && (
          <EmptyState
            title="No datasets yet"
            description="Use Upload dataset to add a CSV of authors and posts."
          />
        )}
        {load.state === "done" && load.datasets.length > 0 && (
          <DataTable rows={load.datasets} columns={columns} />
        )}
      </div>
    </>
  );
}
