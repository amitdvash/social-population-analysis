import FormControl from "@mui/material/FormControl";
import FormHelperText from "@mui/material/FormHelperText";
import FormLabel from "@mui/material/FormLabel";
import MenuItem from "@mui/material/MenuItem";
import Select from "@mui/material/Select";
import SvgIcon, { type SvgIconProps } from "@mui/material/SvgIcon";
import { useId } from "react";

const CHEVRON_SIZE = 16;

export type SelectOption = { value: string; label: string; disabled?: boolean };

export type SelectFieldProps = {
  label: string;
  /** The chosen option's value, or "" when nothing is chosen yet. */
  value: string;
  options: SelectOption[];
  onChange: (value: string) => void;
  /** Shown in the field while nothing is chosen. */
  placeholder?: string;
  helperText?: string;
  /** Replaces the helper text and turns the field red; says how to fix it. */
  error?: string;
  required?: boolean;
  disabled?: boolean;
};

/** The kit's Dropdown chevron, also MultiSelectField's. */
export function Chevron(props: SvgIconProps) {
  return (
    <SvgIcon {...props} sx={{ fontSize: CHEVRON_SIZE }}>
      <path d="M16.59 8.59 12 13.17 7.41 8.59 6 10l6 6 6-6z" />
    </SvgIcon>
  );
}

/** The kit's Dropdown: choose one option from a list, with a label above and help below. */
export function SelectField({
  label,
  value,
  options,
  onChange,
  placeholder,
  helperText,
  error,
  required,
  disabled,
}: SelectFieldProps) {
  const labelId = useId();
  const helperId = useId();
  // `||`, not `??`: an empty error ("") means no error, and keeps the helper text.
  const help = error || helperText;
  const labelFor = (optionValue: string) =>
    options.find((option) => option.value === optionValue)?.label;

  return (
    <FormControl fullWidth error={Boolean(error)} required={required} disabled={disabled}>
      <FormLabel id={labelId}>{label}</FormLabel>
      <Select
        labelId={labelId}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        displayEmpty
        renderValue={(selected) => (selected === "" ? placeholder : labelFor(selected))}
        IconComponent={Chevron}
        aria-describedby={help ? helperId : undefined}
        sx={value === "" ? { color: "text.secondary" } : undefined}
      >
        {options.map((option) => (
          <MenuItem key={option.value} value={option.value} disabled={option.disabled}>
            {option.label}
          </MenuItem>
        ))}
      </Select>
      {help && <FormHelperText id={helperId}>{help}</FormHelperText>}
    </FormControl>
  );
}
