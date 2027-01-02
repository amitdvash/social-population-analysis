import { useState } from "react";

import { Callout, FormDialog, SelectField } from "../design-system";
import { PRICES, withAvailability } from "./llmModels";
import { MissingKeysCallout } from "./MissingKeysCallout";
import { runTitle, type ResumeChoice, type ResumeOption, type Run } from "./runs";
import { SendPostsNotice } from "./SendPostsNotice";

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

/** The authors the run has not finished, or undefined when it did not count them yet. */
const authorsLeft = ({ progress: { done, total } }: Run) =>
  total === null ? undefined : Math.max(total - done, 0);

/** Asks which provider a run goes on with, and says whose account it uses and who gets the posts. */
export function ResumeRunDialog({ run, options, onConfirm, onClose }: ResumeRunDialogProps) {
  const [chosen, setChosen] = useState(options.find((option) => option.is_current));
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
      {chosen?.unavailable_code === null && chosen.needs_own_key && (
        <Callout>From here the run uses your own {chosen.provider_label} account.</Callout>
      )}
      {chosen?.unavailable_code === null && chosen.sends_posts_out && (
        <SendPostsNotice model={chosen} authors={authorsLeft(run)} />
      )}
    </FormDialog>
  );
}
