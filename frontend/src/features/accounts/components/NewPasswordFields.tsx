import { TextInputField } from "../../../design-system";
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "../api";
import { newPasswordErrors } from "../password";

type NewPasswordFieldsProps = {
  value: string;
  onChange: (value: string) => void;
  repeat: string;
  onRepeatChange: (value: string) => void;
  /** The server's reason for refusing the new password, shown when the input looks fine. */
  serverError?: string;
};

/** The new password and its repetition; used by every form that sets a password. */
export function NewPasswordFields({
  value,
  onChange,
  repeat,
  onRepeatChange,
  serverError,
}: NewPasswordFieldsProps) {
  const { valueError, repeatError } = newPasswordErrors(value, repeat, serverError);
  return (
    <>
      <TextInputField
        label="New password"
        type="password"
        autoComplete="new-password"
        maxLength={PASSWORD_MAX_LENGTH}
        helperText={`At least ${PASSWORD_MIN_LENGTH} characters.`}
        value={value}
        onChange={onChange}
        error={valueError}
      />
      <TextInputField
        label="Repeat the new password"
        type="password"
        autoComplete="new-password"
        maxLength={PASSWORD_MAX_LENGTH}
        value={repeat}
        onChange={onRepeatChange}
        error={repeatError}
      />
    </>
  );
}
