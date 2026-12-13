import { NOT_PRINTABLE_ASCII, PASSWORD_ASCII_ONLY_MESSAGE, PASSWORD_MIN_LENGTH } from "./api";

/** What is wrong with a new password and its repetition, as the fields show it. */
export function newPasswordErrors(value: string, repeat: string, serverError?: string) {
  const valueError = NOT_PRINTABLE_ASCII.test(value)
    ? PASSWORD_ASCII_ONLY_MESSAGE
    : value !== "" && value.length < PASSWORD_MIN_LENGTH
      ? `Use at least ${PASSWORD_MIN_LENGTH} characters.`
      : serverError;
  const repeatError =
    repeat !== "" && repeat !== value ? "The two passwords don't match." : undefined;
  return { valueError, repeatError };
}
