import Typography from "@mui/material/Typography";

import { SelectField } from "../../../design-system";
import type { RunChoices } from "../api";
import {
  describeCharacters,
  REASONING_LABELS,
  settingsFor,
  TEXT_LABELS,
  type ReasoningLevel,
  type TextSize,
} from "../runSettings";

// The option of a model that does not take Low; the run then names no level.
const MODEL_DEFAULT = "default";

type ModelSettingsFieldsProps = {
  model: RunChoices["models"][number];
  settings: ReturnType<typeof settingsFor>;
  textLimits: RunChoices["limits"]["text_limits"];
  onReasoningChange: (level: ReasoningLevel | undefined) => void;
  onTextChange: (text: TextSize) => void;
};

/** The reasoning level and the text per author: a field for each the model lets a run choose. */
export function ModelSettingsFields({
  model,
  settings: { reasoning, text },
  textLimits,
  onReasoningChange,
  onTextChange,
}: ModelSettingsFieldsProps) {
  const isUnknown = !model.reasoning_levels;
  const levels = (model.reasoning_levels ?? []).map(({ level }) => level);
  const levelOptions = [
    ...(levels.includes("low") ? [] : [{ value: MODEL_DEFAULT, label: "Model's default" }]),
    ...levels.map((level) => ({ value: level, label: REASONING_LABELS[level] })),
  ];
  const canChooseLevel = levelOptions.length > 1;
  const canChooseText = model.text_sizes.length > 1;
  const characters = (size: TextSize) => describeCharacters(textLimits[size].max_posts_bytes);
  const fixed = [
    ...(canChooseLevel || isUnknown ? [] : [`Reasoning: ${levelOptions[0].label}.`]),
    ...(canChooseText
      ? []
      : [`Text per author: ${TEXT_LABELS[text]}, up to about ${characters(text)}.`]),
  ];
  return (
    <>
      {canChooseLevel && (
        <SelectField
          label="Reasoning"
          helperText="How much the model thinks before it answers. Higher reasoning costs more and takes longer, and is not known to give better scores."
          value={reasoning?.level ?? MODEL_DEFAULT}
          onChange={(value) => onReasoningChange(levels.find((level) => level === value))}
          options={levelOptions}
        />
      )}
      {canChooseText && (
        <SelectField
          label="Text per author"
          helperText={`The most text of each author's posts that is sent. Standard is about ${characters("standard")}. Long is about ${characters("long")}, and makes a difference only when an author's chosen posts are longer than Standard, so raise the posts per author too.`}
          value={text}
          onChange={(value) => onTextChange(value as TextSize)}
          options={model.text_sizes.map((size) => ({ value: size, label: TEXT_LABELS[size] }))}
        />
      )}
      {fixed.length > 0 && (
        <Typography variant="small" sx={{ color: "text.secondary" }}>
          {fixed.join(" ")}{" "}
          {isUnknown
            ? "What else this model offers for reasoning and text could not be read now, so the run uses the defaults."
            : "This model offers no other choice here."}
        </Typography>
      )}
    </>
  );
}
