import Box from "@mui/material/Box";
import Checkbox from "@mui/material/Checkbox";
import FormControlLabel from "@mui/material/FormControlLabel";
import SvgIcon from "@mui/material/SvgIcon";

import { tokens } from "../../theme";

const BOX_SIZE = 20;
const CHECK_SIZE = 14;

export type CheckboxFieldProps = {
  /** Says what is chosen, e.g. a column name. */
  label: React.ReactNode;
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
};

/** The kit's checkbox square, also drawn in a MultiSelectField's options. */
export function CheckboxSquare({ checked }: { checked: boolean }) {
  return (
    <Box
      sx={{
        width: BOX_SIZE,
        height: BOX_SIZE,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        border: 1,
        borderRadius: tokens.radius.sm,
        borderColor: checked ? "primary.main" : "divider",
        bgcolor: checked ? "primary.main" : "background.paper",
        // Text on orange is always dark, and the tick follows that rule.
        color: "primary.contrastText",
      }}
    >
      {checked && (
        <SvgIcon aria-hidden sx={{ fontSize: CHECK_SIZE }}>
          <path d="M9 16.17 4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41z" />
        </SvgIcon>
      )}
    </Box>
  );
}

/** The kit's Checkbox: one option in a list; use several together to choose more than one. */
export function CheckboxField({ label, checked, onChange, disabled }: CheckboxFieldProps) {
  return (
    <FormControlLabel
      label={label}
      disabled={disabled}
      control={
        <Checkbox
          checked={checked}
          onChange={(event) => onChange(event.target.checked)}
          icon={<CheckboxSquare checked={false} />}
          checkedIcon={<CheckboxSquare checked />}
          sx={{
            "&.Mui-focusVisible > div": {
              outline: `2px solid ${tokens.color.accent}`,
              outlineOffset: 2,
            },
            "&.Mui-disabled > div": { opacity: 0.5 },
          }}
        />
      }
    />
  );
}
