import { FormDialog } from "../../../design-system";

type CancelRunDialogProps = {
  /** The run to cancel, or null when the dialog is closed. */
  runName: string | null;
  onConfirm: () => Promise<void>;
  onClose: () => void;
};

/** Asks before stopping a run; finished batches are kept either way. */
export function CancelRunDialog({ runName, onConfirm, onClose }: CancelRunDialogProps) {
  return (
    <FormDialog
      open={runName !== null}
      title={`Cancel ${runName ?? "run"}?`}
      description="The run stops after the current batch. Batches that already finished stay saved, and Resume continues from there."
      cancelLabel="Keep running"
      confirmLabel="Cancel run"
      destructive
      onConfirm={onConfirm}
      onCancel={onClose}
    />
  );
}
