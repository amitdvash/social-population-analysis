import { FormDialog } from "../design-system";
import { SendPostsNotice, type OutsideModel } from "./SendPostsNotice";

type SendPostsDialogProps = {
  model: OutsideModel & { label: string };
  authors: number | undefined;
  onConfirm: () => Promise<void>;
  onCancel: () => void;
};

/** Asks before a run that sends posts to an outside provider starts. */
export function SendPostsDialog({ model, authors, onConfirm, onCancel }: SendPostsDialogProps) {
  return (
    <FormDialog
      open
      title={`Send posts to ${model.provider_label}?`}
      description={`This run asks ${model.label}, which does not run on our own server.`}
      confirmLabel="Send and start run"
      onConfirm={onConfirm}
      onCancel={onCancel}
    >
      <SendPostsNotice model={model} authors={authors} />
    </FormDialog>
  );
}
