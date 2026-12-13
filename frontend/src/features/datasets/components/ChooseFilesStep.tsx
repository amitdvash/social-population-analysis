import Box from "@mui/material/Box";

import { FileUpload, TextInputField } from "../../../design-system";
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
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      <StepIntro
        title="Choose files"
        description="Name the dataset and upload both files. Each must be a CSV with a header row."
      />
      <Box sx={{ width: NAME_WIDTH, maxWidth: "100%" }}>
        <TextInputField
          label="Dataset name"
          placeholder="e.g. twitter_mental_health"
          helperText="Letters, numbers and underscores."
          error={nameError}
          maxLength={100}
          value={name}
          onChange={onNameChange}
        />
      </Box>
      <Box sx={{ width: FILE_UPLOAD_WIDTH, maxWidth: "100%" }}>
        <FileUpload
          label="Authors CSV"
          file={authors?.file ?? null}
          onFileChange={onAuthorsFile}
          error={authors?.error}
        />
      </Box>
      <Box sx={{ width: FILE_UPLOAD_WIDTH, maxWidth: "100%" }}>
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
