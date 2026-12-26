import FormControl from "@mui/material/FormControl";
import FormHelperText from "@mui/material/FormHelperText";
import FormLabel from "@mui/material/FormLabel";
import MenuItem from "@mui/material/MenuItem";
import Select from "@mui/material/Select";
import { useId } from "react";

import { tokens } from "../../theme";
import { CheckboxSquare } from "../CheckboxField/CheckboxField";
import { Chevron, type SelectOption } from "../SelectField/SelectField";

export type MultiSelectFieldProps = {
  label: string;
  /** The chosen options' values, in the options' order; empty when none is chosen. */
  value: string[];
  options: SelectOption[];
  onChange: (value: string[]) => void;
  /** Shown in the field while nothing is chosen, e.g. what choosing nothing means. */
  placeholder?: string;
  helperText?: string;
  /** Replaces the helper text and turns the field red; says how to fix it. */
  error?: string;
  disabled?: boolean;
};

/**
 * The kit's Dropdown for choosing several options: each option has a checkbox, the menu stays
 * open while choosing, and the field lists what is chosen.
 */
export function MultiSelectField({
  label,
  value,
  options,
  onChange,
  placeholder,
  helperText,
  error,
  disabled,
}: MultiSelectFieldProps) {
  const labelId = useId();
  const helperId = useId();
  // `||`, not `??`: an empty error ("") means no error, and keeps the helper text.
  const help = error || helperText;
  const chosenLabels = (chosen: string[]) =>
    options
      .filter((option) => chosen.includes(option.value))
      .map((option) => option.label)
      .join(", ");

  return (
    <FormControl fullWidth error={Boolean(error)} disabled={disabled}>
      <FormLabel id={labelId}>{label}</FormLabel>
      <Select
        multiple
        labelId={labelId}
        value={value}
        onChange={({ target }) => {
          const chosen = typeof target.value === "string" ? target.value.split(",") : target.value;
          // In the options' order, whatever order they were ticked in.
          onChange(options.map((option) => option.value).filter((item) => chosen.includes(item)));
        }}
        displayEmpty
        renderValue={(chosen) => (chosen.length === 0 ? placeholder : chosenLabels(chosen))}
        IconComponent={Chevron}
        aria-describedby={help ? helperId : undefined}
        sx={value.length === 0 ? { color: "text.secondary" } : undefined}
      >
        {options.map((option) => (
          <MenuItem
            key={option.value}
            value={option.value}
            disabled={option.disabled}
            sx={{ gap: tokens.space.sm }}
          >
            {/* The option's aria-selected already tells a screen reader it is ticked. */}
            <CheckboxSquare checked={value.includes(option.value)} />
            {option.label}
          </MenuItem>
        ))}
      </Select>
      {help && <FormHelperText id={helperId}>{help}</FormHelperText>}
    </FormControl>
  );
}
