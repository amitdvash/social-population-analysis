import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";

import { ApiError } from "../../../api/client";

import {
  Callout,
  CellBox,
  DataTable,
  FormDialog,
  PageHeader,
  ProgressBar,
  StatusBadge,
  type Status,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { Loaded } from "../../../shared/Loaded";
import { REFRESH_MS } from "../../../shared/runs";
import { useLoad, useReloadAfterChange } from "../../../shared/useLoad";
import { listFeatures, setFeatureEnabled, type Feature, type FeatureStatus } from "../api";

// Fits a name over a one-line description, and a status over its reason or progress bar.
const ROW_HEIGHT = 76;

const GENERAL_ERROR = "Something went wrong. Check your connection and try again.";

const STATUS_BADGES: Record<FeatureStatus, { status: Status; label: string }> = {
  off: { status: "queued", label: "Off" },
  ready: { status: "done", label: "Ready" },
  needs_setup: { status: "doneWithSkipped", label: "Needs setup" },
  setting_up: { status: "running", label: "Setting up" },
};

function FeatureCell({ feature }: { feature: Feature }) {
  return (
    <CellBox>
      <Box sx={{ minWidth: 0 }}>
        <Typography variant="bodyStrong" component="p" noWrap>
          {feature.name}
        </Typography>
        <Typography variant="small" component="p" sx={{ color: "text.secondary" }} noWrap>
          {feature.description}
        </Typography>
      </Box>
    </CellBox>
  );
}

function StatusCell({ feature }: { feature: Feature }) {
  const badge = STATUS_BADGES[feature.status];
  const progress = feature.setup_progress;
  return (
    <CellBox>
      <Box
        sx={{
          display: "flex",
          flexDirection: "column",
          gap: tokens.space.xs,
          minWidth: 0,
          flex: 1,
        }}
      >
        <Box>
          <StatusBadge status={badge.status} label={badge.label} />
        </Box>
        {feature.reason && (
          <Typography
            variant="small"
            sx={{ color: "text.secondary" }}
            title={feature.reason}
            noWrap
          >
            {feature.reason}
          </Typography>
        )}
        {progress && (
          <ProgressBar
            label={`Setting up ${feature.name}`}
            caption="Setup"
            value={progress.total ? Math.round((100 * progress.done) / progress.total) : 0}
            // The unit is the feature's own (e.g. megabytes), so only the share is shown.
            detail={progress.total ? undefined : "Starting"}
          />
        )}
      </Box>
    </CellBox>
  );
}

/** Admin › Features: turn optional features on or off, and see what each needs. */
export function FeaturesPage() {
  const { load, retry } = useLoad(["features"], listFeatures, {
    refreshAfter: (features) =>
      features.some((feature) => feature.status === "setting_up") ? REFRESH_MS : false,
  });
  const reloadAfterChange = useReloadAfterChange();
  const [turningOff, setTurningOff] = useState<Feature | null>(null);
  const [error, setError] = useState("");

  async function change(feature: Feature, enabled: boolean) {
    setError("");
    try {
      await setFeatureEnabled(feature.key, enabled);
    } catch (caught) {
      // The server saves the change before it queues the setup, so the feature is on even
      // though its setup could not start; the list shows that once it reloads.
      if (caught instanceof ApiError && caught.code === "queue_unavailable") {
        setError(
          `${feature.name} is on, but its setup couldn't start because the job queue is unavailable. Try Run setup again in a few minutes.`,
        );
        await reloadAfterChange();
        return;
      }
      setError(`${feature.name} wasn't turned ${enabled ? "on" : "off"}. ${GENERAL_ERROR}`);
      return;
    }
    setTurningOff(null);
    await reloadAfterChange();
  }

  const columns: GridColDef<Feature>[] = [
    {
      field: "name",
      headerName: "Feature",
      flex: 1,
      renderCell: ({ row }) => <FeatureCell feature={row} />,
    },
    {
      field: "status",
      headerName: "Status",
      width: 320,
      renderCell: ({ row }) => <StatusCell feature={row} />,
    },
    {
      field: "actions",
      headerName: "Action",
      headerAlign: "right",
      width: 240,
      sortable: false,
      align: "right",
      renderCell: ({ row }) => (
        <CellBox>
          <Box
            sx={{
              display: "flex",
              justifyContent: "flex-end",
              width: "100%",
              gap: tokens.space.sm,
            }}
          >
            {row.can_run_setup && (
              <Button variant="text" onClick={() => change(row, true)}>
                Run setup
              </Button>
            )}
            {row.enabled ? (
              <Button variant="text" onClick={() => setTurningOff(row)}>
                Turn off
              </Button>
            ) : (
              <Button variant="text" onClick={() => change(row, true)}>
                Turn on
              </Button>
            )}
          </Box>
        </CellBox>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title="Features"
        description="Turn optional features on or off for everyone. A feature that is off is hidden; its data stays."
      />
      {error && !turningOff && (
        <Box sx={{ mb: tokens.space.md }}>
          <Callout tone="warning">{error}</Callout>
        </Box>
      )}
      <Loaded load={load} onRetry={retry} errorMessage="The features didn't load.">
        {(features) => (
          <DataTable
            rows={features}
            columns={columns}
            getRowId={(feature) => feature.key}
            rowHeight={ROW_HEIGHT}
            hideFooter
          />
        )}
      </Loaded>
      <FormDialog
        open={turningOff !== null}
        title={`Turn off ${turningOff?.name ?? ""}?`}
        description="It disappears from the site for everyone, and its runs can't start. Its results stay, and come back when you turn it on again."
        confirmLabel="Turn off"
        onConfirm={() => (turningOff ? change(turningOff, false) : undefined)}
        onCancel={() => {
          setTurningOff(null);
          setError("");
        }}
      >
        {error && <Callout tone="warning">{error}</Callout>}
      </FormDialog>
    </>
  );
}
