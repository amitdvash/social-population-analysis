import Box from "@mui/material/Box";
import { useState } from "react";

import { CheckboxField, FormDialog } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { scoreLabel } from "../scores";

type ChooseEmotionsDialogProps = {
  /** Every emotion the run scored. */
  emotions: string[];
  chosen: string[];
  onConfirm: (chosen: string[]) => void;
  onCancel: () => void;
};

/** Which of the run's emotions the chart and the table show; at least one stays chosen. */
export function ChooseEmotionsDialog({
  emotions,
  chosen,
  onConfirm,
  onCancel,
}: ChooseEmotionsDialogProps) {
  const [draft, setDraft] = useState(chosen);

  function toggle(key: string, checked: boolean) {
    setDraft(checked ? [...draft, key] : draft.filter((candidate) => candidate !== key));
  }

  return (
    <FormDialog
      open
      title="Choose emotions"
      description="The chart and the table show the emotions you choose. Keep at least one."
      confirmLabel="Show"
      confirmDisabled={draft.length === 0}
      onConfirm={() => onConfirm(draft)}
      onCancel={onCancel}
    >
      <Box
        sx={{
          display: "grid",
          gridTemplateColumns: { xs: "repeat(2, 1fr)", sm: "repeat(3, 1fr)" },
          columnGap: tokens.space.md,
        }}
      >
        {emotions.map((key) => (
          <CheckboxField
            key={key}
            label={scoreLabel(key)}
            checked={draft.includes(key)}
            onChange={(checked) => toggle(key, checked)}
          />
        ))}
      </Box>
    </FormDialog>
  );
}
