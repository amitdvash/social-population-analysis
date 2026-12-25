import FormControl from "@mui/material/FormControl";
import FormHelperText from "@mui/material/FormHelperText";
import FormLabel from "@mui/material/FormLabel";
import { AdapterDayjs } from "@mui/x-date-pickers/AdapterDayjs";
import { DatePicker } from "@mui/x-date-pickers/DatePicker";
import { LocalizationProvider } from "@mui/x-date-pickers/LocalizationProvider";
import dayjs from "dayjs";
import "dayjs/locale/en-gb";
import utc from "dayjs/plugin/utc";
import { useId } from "react";

dayjs.extend(utc);

/** How the field writes a day, e.g. "01 Mar 2026": English in any system language. */
const DATE_FIELD_FORMAT = "DD MMM YYYY";
// Anything but a YYYY-MM-DD day, so the page can say the date is incomplete or not a date.
export const NOT_A_DAY = "invalid";

export type DateFieldProps = {
  label: string;
  /** YYYY-MM-DD; NOT_A_DAY while what is typed isn't a day; "" for none. */
  value: string;
  onChange: (value: string) => void;
  /** The first and last day it offers, YYYY-MM-DD; none for a field with no days. */
  min?: string;
  max?: string;
  error?: string;
  disabled?: boolean;
};

/**
 * The UTC day of a YYYY-MM-DD text, never moved by the time zone. Built from its parts, since
 * dayjs and Date both read the years 0 to 99 as 1900 to 1999, and a year is typed digit by digit.
 */
function dayOf(text: string | undefined) {
  if (!text) return undefined;
  const [year, month, day] = text.split("-").map(Number);
  const date = new Date(0);
  date.setUTCFullYear(year, month - 1, day);
  return dayjs.utc(date);
}

/**
 * A day, typed or picked from a calendar, as the design system's text field lays it out: a
 * label above, the field, and help below. Its own English locale, so the page reads the same
 * on a Hebrew system as on an English one.
 */
export function DateField({ label, value, onChange, min, max, error, disabled }: DateFieldProps) {
  const labelId = useId();
  const helperId = useId();
  const day = value === NOT_A_DAY ? dayjs.utc(NaN) : (dayOf(value) ?? null);

  return (
    <LocalizationProvider dateAdapter={AdapterDayjs} adapterLocale="en-gb">
      <FormControl fullWidth error={Boolean(error)} disabled={disabled}>
        <FormLabel id={labelId}>{label}</FormLabel>
        <DatePicker
          value={day}
          onChange={(next) => onChange(next?.isValid() ? next.format("YYYY-MM-DD") : NOT_A_DAY)}
          format={DATE_FIELD_FORMAT}
          timezone="UTC"
          minDate={dayOf(min)}
          maxDate={dayOf(max)}
          disabled={disabled}
          slotProps={{
            textField: {
              size: "small",
              error: Boolean(error),
              // The field is a group of day, month and year, labelled and described by ours.
              slotProps: {
                input: {
                  "aria-labelledby": labelId,
                  "aria-describedby": error ? helperId : undefined,
                },
              },
            },
            openPickerButton: { "aria-label": `Choose ${label}` },
          }}
        />
        {error && <FormHelperText id={helperId}>{error}</FormHelperText>}
      </FormControl>
    </LocalizationProvider>
  );
}
