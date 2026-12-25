import { useEffect } from "react";

import { FormDialog } from "../design-system";
import { isActive, runTitle, type Run } from "./runs";

type CancelRunDialogProps = {
  /** The run to cancel, or null when the dialog is closed. */
  run: Run | null;
  onConfirm: (run: Run) => Promise<void>;
  onClose: () => void;
};

const WHAT_HAPPENS = {
  queued: "It has not started, so it will never start.",
  running: "It stops after the batch it is working on; that batch is still saved.",
};

/** Asks before stopping a run, and says what happens to the work done so far. */
export function CancelRunDialog({ run, onConfirm, onClose }: CancelRunDialogProps) {
  const consequence = run?.status === "queued" ? WHAT_HAPPENS.queued : WHAT_HAPPENS.running;
  return (
    <FormDialog
      open={run !== null}
      title={run ? `Cancel ${runTitle(run)}?` : "Cancel run?"}
      description={`${consequence} Batches that already finished stay saved. A cancelled run cannot be resumed.`}
      cancelLabel="Keep run"
      confirmLabel="Cancel run"
      destructive
      onConfirm={async () => {
        if (run) await onConfirm(run);
        onClose();
      }}
      onCancel={onClose}
    />
  );
}

/**
 * The dialog follows the run as the list refreshes: its wording tracks the run's status, and
 * it closes once the run is no longer queued or running, since there is nothing left to cancel.
 */
export function CancelDialogForRun({
  run,
  onConfirm,
  onClose,
}: {
  run: Run | undefined;
  onConfirm: (run: Run) => Promise<void>;
  onClose: () => void;
}) {
  const cancellable = run && isActive(run) ? run : null;
  useEffect(() => {
    if (run && !cancellable) onClose();
  }, [run, cancellable, onClose]);
  return <CancelRunDialog run={cancellable} onConfirm={onConfirm} onClose={onClose} />;
}
