import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";
import { useParams } from "react-router";

import {
  DataTable,
  KeyValueList,
  PageHeader,
  ProgressBar,
  SectionCard,
  StatCard,
  StatusBadge,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount, formatStarted } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad, useReloadAfterChange } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { cancelRun, getRun, type RunDetails } from "../api";
import { CancelRunDialog } from "../components/CancelRunDialog";

type LogEntry = RunDetails["log"][number];

const logColumns: GridColDef<LogEntry>[] = [
  { field: "time", headerName: "Time", width: 86 },
  { field: "event", headerName: "Event", flex: 1 },
];

/** "1 h 48 min", "25 min". */
function formatMinutes(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return hours === 0 ? `${rest} min` : `${hours} h ${rest} min`;
}

/** "started today at 09:12", "started yesterday", "started 1 Dec 2026". */
function describeStart(iso: string): string {
  const started = formatStarted(iso).replace(/^Today /, "today at ");
  return `started ${started === "Yesterday" ? "yesterday" : started}`;
}

/** One run: progress, the parameters it was started with, and its log. */
export function RunDetailPage() {
  const projectId = useProjectId();
  const runId = Number(useParams().runId);
  const { load, retry } = useLoad(["run", projectId, runId], () => getRun(projectId, runId));
  const reloadAfterChange = useReloadAfterChange();
  const [isCancelling, setIsCancelling] = useState(false);

  return (
    <Loaded load={load} onRetry={retry} errorMessage="The run didn't load.">
      {(run) => {
        const title = `${run.name} · run #${run.id}`;
        const isActive = run.status === "running" || run.status === "queued";
        return (
          <>
            <PageHeader
              breadcrumbs={[{ label: "Runs", to: `/projects/${projectId}/runs` }, { label: title }]}
              title={title}
              description={`${run.dataset_name} · ${describeStart(run.started_at)} by ${run.started_by}`}
              action={
                isActive && (
                  <Button variant="outlined" onClick={() => setIsCancelling(true)}>
                    Cancel run
                  </Button>
                )
              }
            />
            <Box
              sx={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: tokens.space.md }}
            >
              <StatCard
                label="Progress"
                value={`${run.percent}%`}
                caption={`${formatCount(run.authors_done)} of ${formatCount(run.authors_total)} authors`}
              />
              <StatCard
                label="Batches"
                value={`${run.batches_done} / ${run.batches_total}`}
                caption={`${run.batch_size} authors per batch`}
              />
              <StatCard
                label="Running for"
                value={formatMinutes(run.running_minutes)}
                caption={
                  run.minutes_left === null
                    ? undefined
                    : `About ${Math.round(run.minutes_left / 60)} hours left`
                }
              />
              <StatCard label="LLM cost" value={run.llm_cost} caption={run.llm_cost_note} />
            </Box>
            <SectionCard title="Progress">
              <Box sx={{ display: "flex", alignItems: "center", gap: tokens.space.sm }}>
                <StatusBadge status={run.status} />
                {run.status === "running" && (
                  <Typography variant="body" component="span">
                    Batch {run.batches_done + 1} is running
                  </Typography>
                )}
              </Box>
              <ProgressBar
                value={run.percent}
                label="Authors scored"
                detail={`${formatCount(run.authors_done)} / ${formatCount(run.authors_total)}`}
              />
              <Typography variant="small" sx={{ color: "text.secondary" }}>
                Each batch is saved when it finishes. If the run stops, Resume continues from the
                last finished batch, so no LLM call is paid for twice.
              </Typography>
            </SectionCard>
            <Box
              sx={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: tokens.space.md }}
            >
              <SectionCard
                title="Parameters"
                description="Saved with the run so the scores can be reproduced."
              >
                <KeyValueList items={run.parameters} />
              </SectionCard>
              <SectionCard title="Log">
                <DataTable
                  rows={run.log}
                  columns={logColumns}
                  getRowId={(row) => `${row.time} ${row.event}`}
                  hideFooter
                />
              </SectionCard>
            </Box>
            <CancelRunDialog
              runName={isCancelling ? run.name : null}
              onConfirm={async () => {
                await cancelRun(projectId, run.id);
                setIsCancelling(false);
                await reloadAfterChange();
              }}
              onClose={() => setIsCancelling(false)}
            />
          </>
        );
      }}
    </Loaded>
  );
}
