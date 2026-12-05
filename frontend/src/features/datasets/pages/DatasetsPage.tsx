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
} from "../../../design-system";
import { listDatasets, type DatasetOut } from "../api";

type Load = { state: "loading" } | { state: "error" } | { state: "done"; datasets: DatasetOut[] };

// created_at has a time and a timezone, so the day shown is the user's own day.
const dateFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
});
const formatCount = (count: number) => count.toLocaleString("en-US");

const columns: GridColDef<DatasetOut>[] = [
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
    valueFormatter: (value: string) => dateFormat.format(new Date(value)),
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
            description="Datasets added to this project will appear here."
          />
        )}
        {load.state === "done" && load.datasets.length > 0 && (
          <DataTable rows={load.datasets} columns={columns} />
        )}
      </div>
    </>
  );
}
