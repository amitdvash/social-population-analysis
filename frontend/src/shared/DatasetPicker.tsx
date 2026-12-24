import Box from "@mui/material/Box";

import { SelectField } from "../design-system";

// The filter dropdowns' width in the Figma screens.
const PICKER_WIDTH = 320;

type DatasetPickerProps = {
  datasets: { id: number; name: string }[];
  /** The chosen dataset's id, or null when none is chosen. */
  value: number | null;
  onChange: (datasetId: number) => void;
};

/** The dropdown that chooses which of the project's datasets a page shows. */
export function DatasetPicker({ datasets, value, onChange }: DatasetPickerProps) {
  return (
    <Box sx={{ width: PICKER_WIDTH, maxWidth: "100%" }}>
      <SelectField
        label="Dataset"
        placeholder="Choose a dataset"
        value={value === null ? "" : String(value)}
        onChange={(chosen) => onChange(Number(chosen))}
        options={datasets.map(({ id, name }) => ({ value: String(id), label: name }))}
      />
    </Box>
  );
}
