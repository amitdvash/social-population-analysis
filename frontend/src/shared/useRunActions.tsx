import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import { useState, type MouseEvent, type ReactNode } from "react";

import { Callout } from "../design-system";
import { tokens } from "../design-system/theme";
import { CancelDialogForRun } from "./CancelRunDialog";
import { canResume, isActive, type Run } from "./runs";
import { useCancelRun } from "./useCancelRun";
import { useResumeRun } from "./useResumeRun";
import { useStopRun } from "./useStopRun";

// Narrower padding than the theme's, so three buttons fit a row beside the list's other columns.
const COMPACT_BUTTON = { px: tokens.space.sm, minWidth: 0 };

// The compact buttons' widths, measured from Open Sans SemiBold 14 px with their padding and
// border. The gap is the buttons' row gap, and the padding the table cell's on both sides.
const BUTTON_WIDTHS = { resume: 73, stop: 49, cancel: 62 };
const BUTTON_GAP = Number.parseInt(tokens.space.xs, 10);
const CELL_PADDING = 2 * Number.parseInt(tokens.space.md, 10);
// DataGrid's smallest column, for a list whose runs show no button.
const NO_ACTIONS_WIDTH = 50;

/** The buttons a run shows: Resume when it can resume, Stop and Cancel while it is active. */
function buttonNames(run: Run, now: Date): (keyof typeof BUTTON_WIDTHS)[] {
  return [
    ...(canResume(run, now) ? (["resume"] as const) : []),
    ...(isActive(run) ? (["stop", "cancel"] as const) : []),
  ];
}

/**
 * The width of a list's actions column for the runs it shows: as wide as the most buttons one
 * run shows, so a list of finished runs gives that space to its other columns. Resume, Stop
 * and Cancel together, on a run queued for over an hour, take 224 px.
 */
export function runActionsWidth(runs: readonly Run[], now = new Date()): number {
  const widths = runs.map((run) => {
    const names = buttonNames(run, now);
    if (names.length === 0) return NO_ACTIONS_WIDTH;
    const buttons = names.reduce((total, name) => total + BUTTON_WIDTHS[name], 0);
    return CELL_PADDING + buttons + BUTTON_GAP * (names.length - 1);
  });
  return Math.max(NO_ACTIONS_WIDTH, ...widths);
}

/**
 * Resume, Stop and Cancel on a list of runs. `buttonsFor` fills a row's actions cell, and
 * `feedback` goes once above the list: why an action was refused, and the resume and
 * cancel dialogs.
 * Stop keeps a run to resume later; Cancel ends it for good, so it asks first.
 */
export function useRunActions(projectId: number) {
  const { resume, error: resumeError, isResuming, resumeDialog } = useResumeRun(projectId);
  const { stop, error: stopError, isStopping } = useStopRun(projectId);
  const { cancel, error: cancelError, isCancelling } = useCancelRun(projectId);
  const [runIdToCancel, setRunIdToCancel] = useState<number | null>(null);

  // A click on a button must not reach the row, which opens the run.
  const onlyThisButton = (act: () => void) => (event: MouseEvent) => {
    event.stopPropagation();
    act();
  };

  function buttonsFor(run: Run): ReactNode {
    return (
      <Box sx={{ display: "flex", gap: tokens.space.xs }}>
        {canResume(run) && (
          <Button
            sx={COMPACT_BUTTON}
            variant="outlined"
            disabled={isResuming}
            onClick={onlyThisButton(() => void resume(run))}
          >
            Resume
          </Button>
        )}
        {isActive(run) && (
          <Button
            sx={COMPACT_BUTTON}
            variant="outlined"
            disabled={isStopping}
            onClick={onlyThisButton(() => void stop(run))}
          >
            Stop
          </Button>
        )}
        {isActive(run) && (
          <Button
            sx={COMPACT_BUTTON}
            variant="text"
            disabled={isCancelling}
            onClick={onlyThisButton(() => setRunIdToCancel(run.id))}
          >
            Cancel
          </Button>
        )}
      </Box>
    );
  }

  function feedback(runs: readonly Run[]): ReactNode {
    return (
      <>
        {resumeError && <Callout tone="warning">{resumeError}</Callout>}
        {stopError && <Callout tone="warning">{stopError}</Callout>}
        {cancelError && <Callout tone="warning">{cancelError}</Callout>}
        {resumeDialog}
        <CancelDialogForRun
          run={runs.find((run) => run.id === runIdToCancel)}
          onConfirm={cancel}
          onClose={() => setRunIdToCancel(null)}
        />
      </>
    );
  }

  return { buttonsFor, feedback };
}
