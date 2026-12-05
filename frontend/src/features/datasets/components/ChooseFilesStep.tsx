import Box from "@mui/material/Box";
import FormControl from "@mui/material/FormControl";
import FormHelperText from "@mui/material/FormHelperText";
import FormLabel from "@mui/material/FormLabel";
import OutlinedInput from "@mui/material/OutlinedInput";
import { useId } from "react";

import { FileUpload } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { StepIntro } from "./StepIntro";

// The widths the fields have in the Figma screen.
const NAME_WIDTH = 320;
const FILE_UPLOAD_WIDTH = 440;

/** A chosen CSV and its column names; `columns` is null while the header is being read. */
export type ChosenCsv = { file: File; columns: string[] | null; error?: string };

type ChooseFilesStepProps = {
  name: string;
  onNameChange: (name: string) => void;
  /** Replaces the name's helper text; says how to fix it. */
  nameError?: string;
  authors: ChosenCsv | null;
  posts: ChosenCsv | null;
  onAuthorsFile: (file: File) => void;
  onPostsFile: (file: File) => void;
};

/** Step 1 of the upload: the dataset name and the two CSV files. */
export function ChooseFilesStep({
  name,
  onNameChange,
  nameError,
  authors,
  posts,
  onAuthorsFile,
  onPostsFile,
}: ChooseFilesStepProps) {
  const inputId = useId();
  const helperId = useId();

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      <StepIntro
        title="Choose files"
        description="Name the dataset and upload both files. Each must be a CSV with a header row."
      />
      <FormControl error={Boolean(nameError)} sx={{ width: NAME_WIDTH }}>
        <FormLabel htmlFor={inputId}>Dataset name</FormLabel>
        <OutlinedInput
          id={inputId}
          value={name}
          onChange={(event) => onNameChange(event.target.value)}
          placeholder="e.g. twitter_mental_health"
          inputProps={{ maxLength: 100, "aria-describedby": helperId }}
        />
        <FormHelperText id={helperId}>
          {nameError || "Letters, numbers and underscores."}
        </FormHelperText>
      </FormControl>
      <Box sx={{ width: FILE_UPLOAD_WIDTH }}>
        <FileUpload
          label="Authors CSV"
          file={authors?.file ?? null}
          onFileChange={onAuthorsFile}
          error={authors?.error}
        />
      </Box>
      <Box sx={{ width: FILE_UPLOAD_WIDTH }}>
        <FileUpload
          label="Posts CSV"
          file={posts?.file ?? null}
          onFileChange={onPostsFile}
          error={posts?.error}
        />
      </Box>
    </Box>
  );
}
