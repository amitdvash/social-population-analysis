import { useState } from "react";

import { Callout, FormDialog, SelectField } from "../design-system";
import { PRICES, withAvailability } from "./llmModels";
import { MissingKeysCallout } from "./MissingKeysCallout";
import { runTitle, type ResumeChoice, type ResumeOption, type Run } from "./runs";

type ResumeRunDialogProps = {
  run: Run;
  /** What the run may resume with. */
  options: ResumeOption[];
  onConfirm: (choice: ResumeChoice) => Promise<void>;
  onClose: () => void;
};

// A model's name may contain any separator.
const optionKey = ({ provider, model }: ResumeOption) => JSON.stringify([provider, model]);

function describeOption(option: ResumeOption): string {
  const name = option.sends_posts_out
    ? `${option.provider_label} · ${PRICES[option.price]}`
    : option.provider_label;
  return withAvailability(name, option);
}

/** What changes for the user and the posts once the run goes on with this provider. */
function describeConsequences({ provider_label, needs_own_key, sends_posts_out }: ResumeOption) {
  return [
    ...(needs_own_key ? [`From here the run uses your own ${provider_label} account.`] : []),
    ...(sends_posts_out
      ? [`Author posts will be sent to an outside service, ${provider_label}.`]
      : []),
  ].join(" ");
}

/** Asks which provider a run goes on with, and says whose account it then uses. */
export function ResumeRunDialog({ run, options, onConfirm, onClose }: ResumeRunDialogProps) {
  const [chosen, setChosen] = useState(options.find((option) => option.is_current));
  const consequences = chosen ? describeConsequences(chosen) : "";
  return (
    <FormDialog
      open
      title={`Resume ${runTitle(run)}?`}
      description={`It continues with the same model, ${options[0].label}, from the last finished batch. To use a different model, start a new run.`}
      confirmLabel="Resume run"
      confirmDisabled={!chosen || chosen.unavailable_code !== null}
      onConfirm={async () => {
        if (chosen) await onConfirm({ provider: chosen.provider, model: chosen.model });
        onClose();
      }}
      onCancel={onClose}
    >
      <SelectField
        label="Provider"
        value={chosen ? optionKey(chosen) : ""}
        placeholder="Choose a provider"
        onChange={(key) => setChosen(options.find((option) => optionKey(option) === key))}
        options={options.map((option) => ({
          value: optionKey(option),
          label: describeOption(option),
          disabled: option.unavailable_code !== null,
        }))}
      />
      {options
        .filter((option) => option.unavailable_code === "not_ready")
        .map((option) => (
          <Callout key={optionKey(option)} tone="warning">
            {option.provider_label}: {option.unavailable_reason}
          </Callout>
        ))}
      <MissingKeysCallout models={options} />
      {chosen?.unavailable_code === null && consequences && (
        <Callout tone="warning">{consequences}</Callout>
      )}
    </FormDialog>
  );
}
