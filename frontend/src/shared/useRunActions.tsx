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

/**
 * The width of a list's actions column: Resume, Stop and Cancel together, on a run queued for
 * over an hour. With the list's other columns it fits a 1280 px screen without scrolling.
 */
export const RUN_ACTIONS_WIDTH = 224;

// Narrower padding than the theme's, so three buttons fit a row beside the list's other columns.
const COMPACT_BUTTON = { px: tokens.space.sm, minWidth: 0 };

/**
 * Resume, Stop and Cancel on a list of runs. `buttonsFor` fills a row's actions cell, and
 * `feedback` goes once above the list: why an action was refused, and the cancel dialog.
 * Stop keeps a run to resume later; Cancel ends it for good, so it asks first.
 */
export function useRunActions(projectId: number) {
  const { resume, error: resumeError, isResuming } = useResumeRun(projectId);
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
