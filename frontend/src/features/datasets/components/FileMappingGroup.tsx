import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";

import { CheckboxField, SelectField } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { extraColumns, type FieldSpec, type FileMappingDraft } from "../columnMapping";

// The Dropdown width in the Figma screen.
const FIELD_WIDTH = 320;

type FileMappingGroupProps<Key extends string> = {
  /** e.g. "Authors file · authors.csv". */
  title: string;
  specs: FieldSpec<Key>[];
  columns: string[];
  draft: FileMappingDraft<Key>;
  onChange: (draft: FileMappingDraft<Key>) => void;
  /** Under the extra columns, says what they are kept as. */
  extraHelperText: string;
};

/** One file's part of the mapping step: a dropdown per field, then extra columns to keep. */
export function FileMappingGroup<Key extends string>({
  title,
  specs,
  columns,
  draft,
  onChange,
  extraHelperText,
}: FileMappingGroupProps<Key>) {
  const extras = extraColumns(columns, draft);
  const columnOptions = columns.map((column) => ({ value: column, label: column }));

  function setField(key: Key, column: string) {
    onChange({ ...draft, fields: { ...draft.fields, [key]: column } });
  }

  function setKept(column: string, isKept: boolean) {
    const others = draft.metadata.filter((kept) => kept !== column);
    onChange({ ...draft, metadata: isKept ? [...others, column] : others });
  }

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      <Typography variant="bodyStrong" component="h3" sx={{ color: tokens.color.heading }}>
        {title}
      </Typography>
      <Box
        sx={{
          display: "grid",
          gridTemplateColumns: { xs: "minmax(0, 1fr)", md: `repeat(2, ${FIELD_WIDTH}px)` },
          columnGap: tokens.space.lg,
          rowGap: tokens.space.md,
        }}
      >
        {specs.map((spec) => (
          <SelectField
            key={spec.key}
            label={spec.label}
            required={spec.required}
            value={draft.fields[spec.key]}
            onChange={(column) => setField(spec.key, column)}
            options={
              spec.required ? columnOptions : [{ value: "", label: "None" }, ...columnOptions]
            }
            placeholder={spec.required ? "Choose a column" : "None"}
            helperText={spec.helperText}
            error={
              spec.required && draft.fields[spec.key] === ""
                ? `Choose the column that holds the ${spec.holds}.`
                : undefined
            }
          />
        ))}
      </Box>
      {extras.length > 0 && (
        <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.sm }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: tokens.space.md }}>
            <Typography variant="bodyStrong" sx={{ color: tokens.color.heading }}>
              Extra columns to keep (optional)
            </Typography>
            <Button variant="text" onClick={() => onChange({ ...draft, metadata: extras })}>
              Select all
            </Button>
          </Box>
          <Box sx={{ display: "flex", flexWrap: "wrap", columnGap: tokens.space.lg }}>
            {extras.map((column) => (
              <CheckboxField
                key={column}
                label={column}
                checked={draft.metadata.includes(column)}
                onChange={(isKept) => setKept(column, isKept)}
              />
            ))}
          </Box>
          <Typography variant="small" sx={{ color: "text.secondary", maxWidth: FIELD_WIDTH }}>
            {extraHelperText}
          </Typography>
        </Box>
      )}
    </Box>
  );
}
