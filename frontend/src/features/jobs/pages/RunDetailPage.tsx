import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { useParams } from "react-router";

import {
  Callout,
  CardGrid,
  KeyValueList,
  PageHeader,
  ProgressBar,
  SectionCard,
  StatCard,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { listDatasets } from "../../../shared/datasets";
import { formatDateTime, formatStarted } from "../../../shared/format";
import { CancelRunDialog } from "../../../shared/CancelRunDialog";
import { Loaded } from "../../../shared/Loaded";
import {
  canResume,
  describeProgress,
  getRun,
  humanize,
  isActive,
  percentDone,
  REFRESH_MS,
  runTitle,
  type Run,
  type RunDetail,
} from "../../../shared/runs";
import { datasetLabel, SHARED_PARAMS, sharedRunParameters } from "../../../shared/runScope";
import { RunStatusBadge } from "../../../shared/RunStatusBadge";
import { useCancelRun } from "../../../shared/useCancelRun";
import { useLoad } from "../../../shared/useLoad";
import { useNow } from "../../../shared/useNow";
import { useProjectId } from "../../../shared/useProjectId";
import { useResumeRun } from "../../../shared/useResumeRun";
import { useStopRun } from "../../../shared/useStopRun";
import { DeleteRunButton } from "../components/DeleteRunButton";
import { formatMinutes, formatParam, runHistory, timeLeft, withLocalTimes } from "../run";
import { useDeleteRun } from "../useDeleteRun";

/** "started today at 09:12", "started yesterday", "started 1 Dec 2026". */
function describeStart(iso: string): string {
  const started = formatStarted(iso).replace(/^Today /, "today at ");
  return `started ${started === "Yesterday" ? "yesterday" : started}`;
}

function describeStartAndRequester(run: Run): string {
  const by = `by ${run.requested_by.full_name}`;
  return run.started_at === null
    ? `Waiting to start · requested ${by}`
    : `${describeStart(run.started_at)} ${by}`;
}

// An interrupted run, and one that a user stopped, has no error from the job itself.
const INTERRUPTED_MESSAGE = "The server stopped this run before it finished.";
// Resume is refused until the batch it was on is saved, so the message says so.
const STOPPED_MESSAGE = "This run was stopped. It saves the batch it was on first.";

/** Why an unfinished run ended, what it has finished, and where Resume goes on. */
function describeUnfinished(run: Run): string {
  const error = run.error && withLocalTimes(run.error.message);
  if (run.status === "stopped" && error)
    return run.progress.done === 0
      ? `${error} No batch was finished yet.`
      : `${error} Finished so far: ${describeProgress(run)}. Resume continues after them.`;
  const reason = run.status === "stopped" ? STOPPED_MESSAGE : INTERRUPTED_MESSAGE;
  return `${error ?? reason} Resume continues from the last finished batch.`;
}

/** The analysis's own parameters in its words, or as stored when it words none. */
const ownParameters = (run: RunDetail) =>
  run.own_parameters ??
  Object.entries(run.params)
    .filter(([key]) => !SHARED_PARAMS.includes(key))
    .map(([key, value]) => ({ label: humanize(key), value: formatParam(value) }));

/** The rows every analysis has, in the same order, then the analysis's own. */
function useParameters(run: RunDetail, projectId: number) {
  const { load } = useLoad(["datasets", projectId], () => listDatasets(projectId));
  const dataset =
    load.state === "done"
      ? load.data.find((candidate) => candidate.id === run.params.dataset_id)
      : undefined;
  // Without its dataset (gone, or not loaded) a choice reads by population name.
  const shared = sharedRunParameters(run.params, dataset?.report.population_counts !== null);
  // The authors' wording depends on the dataset too, so both wait rather than change on screen.
  const worded = (value: string) => (load.state === "loading" ? "Loading…" : value);
  return [
    { label: "Dataset", value: worded(datasetLabel(dataset, run.params.dataset_id)) },
    { label: "Authors", value: worded(shared.authors) },
    { label: "Dates", value: shared.dates },
    { label: "Languages", value: shared.languages },
    ...(shared.sampleSeed === null ? [] : [{ label: "Sample seed", value: shared.sampleSeed }]),
    ...ownParameters(run),
  ];
}

function RunBody({ run, projectId }: { run: RunDetail; projectId: number }) {
  const { resume, error: resumeError, isResuming, resumeDialog } = useResumeRun(projectId);
  const { cancel, error: cancelError, isCancelling } = useCancelRun(projectId);
  const { stop, error: stopError, isStopping } = useStopRun(projectId);
  const { remove, error: deleteError } = useDeleteRun(run);
  const [isCancelDialogOpen, setIsCancelDialogOpen] = useState(false);
  // A run that finished while the dialog was open closes it, and it must not reopen later.
  if (isCancelDialogOpen && !isActive(run)) setIsCancelDialogOpen(false);
  const now = useNow(REFRESH_MS, isActive(run));
  const title = runTitle(run);
  const left = timeLeft(run);
  const percent = percentDone(run);
  const { done, total } = run.progress;
  const unfinished = canResume(run, now) && run.status !== "queued";
  const parameters = useParameters(run, projectId);
  const history = runHistory(run).map(({ at, event }) => ({
    label: formatDateTime(at),
    value: event,
  }));

  return (
    <>
      <PageHeader
        breadcrumbs={[{ label: "Runs", to: `/projects/${projectId}/runs` }, { label: title }]}
        title={title}
        description={describeStartAndRequester(run)}
        action={
          (canResume(run) || isActive(run) || run.can_delete) && (
            <Box sx={{ display: "flex", gap: tokens.space.sm }}>
              {canResume(run) && (
                <Button variant="outlined" disabled={isResuming} onClick={() => void resume(run)}>
                  Resume run
                </Button>
              )}
              {isActive(run) && (
                <Button variant="outlined" disabled={isStopping} onClick={() => void stop(run)}>
                  Stop run
                </Button>
              )}
              {isActive(run) && (
                <Button
                  variant="outlined"
                  disabled={isCancelling}
                  onClick={() => setIsCancelDialogOpen(true)}
                >
                  Cancel run
                </Button>
              )}
              {run.can_delete && <DeleteRunButton run={run} onDelete={remove} />}
            </Box>
          )
        }
      />
      {unfinished && <Callout tone="warning">{describeUnfinished(run)}</Callout>}
      {resumeError && <Callout tone="warning">{resumeError}</Callout>}
      {cancelError && <Callout tone="warning">{cancelError}</Callout>}
      {stopError && <Callout tone="warning">{stopError}</Callout>}
      {deleteError && <Callout tone="warning">{deleteError}</Callout>}
      <CardGrid columns="repeat(3, 1fr)">
        <StatCard label="Progress" value={`${percent}%`} />
        <StatCard
          label="Batches"
          value={total === null ? String(done) : `${done} / ${total}`}
          caption={total === null ? "The total is not known yet" : undefined}
        />
        <StatCard
          label="Running for"
          value={
            run.started_at === null ? "Not started" : formatMinutes(run.running_seconds * 1000)
          }
          caption={left === null ? undefined : `About ${formatMinutes(left)} left`}
        />
      </CardGrid>
      <SectionCard title="Progress">
        <Box sx={{ display: "flex", alignItems: "center", gap: tokens.space.sm }}>
          <RunStatusBadge status={run.status} />
          {run.status === "running" && (
            <Typography variant="body" component="span">
              Batch {done + 1} is running
            </Typography>
          )}
        </Box>
        <ProgressBar value={percent} label="Batches finished" detail={describeProgress(run)} />
        <Typography variant="small" sx={{ color: "text.secondary" }}>
          Each batch is saved when it finishes. If the run stops, Resume continues from the last
          finished batch, so no finished work is repeated.
        </Typography>
      </SectionCard>
      <CardGrid columns="repeat(2, minmax(0, 1fr))">
        <SectionCard
          title="Parameters"
          description="Saved with the run so the scores can be reproduced. Scores are research estimates, never a diagnosis."
        >
          <KeyValueList items={parameters} />
        </SectionCard>
        <SectionCard title="History">
          {history.length === 0 ? (
            <Typography variant="body">Nothing recorded yet.</Typography>
          ) : (
            <KeyValueList items={history} />
          )}
        </SectionCard>
      </CardGrid>
      {resumeDialog}
      <CancelRunDialog
        run={isCancelDialogOpen && isActive(run) ? run : null}
        onConfirm={cancel}
        onClose={() => setIsCancelDialogOpen(false)}
      />
    </>
  );
}

/** One run: progress and the parameters it was started with; refreshes while it is active. */
export function RunDetailPage() {
  const projectId = useProjectId();
  const runId = Number(useParams().runId);
  const { load, retry } = useLoad(["run", projectId, runId], () => getRun(projectId, runId), {
    refreshAfter: (run) => (isActive(run) ? REFRESH_MS : false),
  });

  return (
    <Loaded load={load} onRetry={retry} errorMessage="The run didn't load.">
      {(run) => <RunBody run={run} projectId={projectId} />}
    </Loaded>
  );
}
