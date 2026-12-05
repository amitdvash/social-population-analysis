import Box from "@mui/material/Box";

import { tokens } from "../../../design-system/theme";
import { AUTHOR_FIELDS, POST_FIELDS, type AuthorsDraft, type PostsDraft } from "../columnMapping";
import { FileMappingGroup } from "./FileMappingGroup";
import { StepIntro } from "./StepIntro";

type FileColumns<Draft> = {
  fileName: string;
  columns: string[];
  draft: Draft;
  onChange: (draft: Draft) => void;
};

type MapColumnsStepProps = {
  authors: FileColumns<AuthorsDraft>;
  posts: FileColumns<PostsDraft>;
};

/** Step 2 of the upload: which column in each file holds each field. */
export function MapColumnsStep({ authors, posts }: MapColumnsStepProps) {
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      <StepIntro
        title="Map columns"
        description="Tell us which column in each file holds each field. Fields marked * are required. Upload dataset sends the files and the mapping."
      />
      <FileMappingGroup
        title={`Authors file · ${authors.fileName}`}
        specs={AUTHOR_FIELDS}
        columns={authors.columns}
        draft={authors.draft}
        onChange={authors.onChange}
        extraHelperText="Kept as extra information about each author. Columns you leave unticked are not saved."
      />
      <FileMappingGroup
        title={`Posts file · ${posts.fileName}`}
        specs={POST_FIELDS}
        columns={posts.columns}
        draft={posts.draft}
        onChange={posts.onChange}
        extraHelperText="Kept as extra information about each post. Columns you leave unticked are not saved."
      />
    </Box>
  );
}
