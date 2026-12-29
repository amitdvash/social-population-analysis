import Button from "@mui/material/Button";
import { useState } from "react";

import { FormDialog } from "../../../design-system";
import { runTitle, type Run } from "../../../shared/runs";

type DeleteRunButtonProps = { run: Run; onDelete: () => Promise<void> };

/** Deletes a finished run for good, after asking. */
export function DeleteRunButton({ run, onDelete }: DeleteRunButtonProps) {
  const [isAsking, setIsAsking] = useState(false);
  const keepResults =
    run.status === "succeeded" ? " Download the results first if you still need them." : "";
  return (
    <>
      <Button variant="outlined" onClick={() => setIsAsking(true)}>
        Delete run
      </Button>
      <FormDialog
        open={isAsking}
        title={`Delete ${runTitle(run)}?`}
        description={`The results and history of this run are deleted for good. This cannot be undone.${keepResults}`}
        cancelLabel="Keep run"
        confirmLabel="Delete run"
        destructive
        onConfirm={async () => {
          await onDelete();
          setIsAsking(false);
        }}
        onCancel={() => setIsAsking(false)}
      />
    </>
  );
}
