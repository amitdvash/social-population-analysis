import FormControl from "@mui/material/FormControl";
import FormHelperText from "@mui/material/FormHelperText";
import FormLabel from "@mui/material/FormLabel";
import OutlinedInput from "@mui/material/OutlinedInput";
import { useId } from "react";

export type TextInputFieldProps = {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  helperText?: string;
  /** Replaces the helper text and turns the field red; says how to fix it. */
  error?: string;
  /** `date` takes and gives YYYY-MM-DD, and "" while the date is incomplete. */
  type?: "text" | "email" | "password" | "number" | "date";
  required?: boolean;
  disabled?: boolean;
  autoComplete?: string;
  maxLength?: number;
};

/** The kit's Text input: a label above, the field, and help below. */
export function TextInputField({
  label,
  value,
  onChange,
  placeholder,
  helperText,
  error,
  type = "text",
  required,
  disabled,
  autoComplete,
  maxLength,
}: TextInputFieldProps) {
  const inputId = useId();
  const helperId = useId();
  // `||`, not `??`: an empty error ("") means no error, and keeps the helper text.
  const help = error || helperText;

  return (
    <FormControl fullWidth error={Boolean(error)} required={required} disabled={disabled}>
      <FormLabel htmlFor={inputId}>{label}</FormLabel>
      <OutlinedInput
        id={inputId}
        type={type}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        autoComplete={autoComplete}
        inputProps={{ maxLength, "aria-describedby": help ? helperId : undefined }}
      />
      {help && <FormHelperText id={helperId}>{help}</FormHelperText>}
    </FormControl>
  );
}
