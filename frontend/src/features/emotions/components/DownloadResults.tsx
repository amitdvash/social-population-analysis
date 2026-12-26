import Box from "@mui/material/Box";

import { SectionCard } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { DownloadFile } from "../../../shared/DownloadFile";
import { downloadUrl, type DownloadLevel, type Weighting } from "../api";
import { fitsInExcel } from "../scores";

type DownloadResultsProps = {
  projectId: number;
  runId: number;
  /** How many rows each file has, to tell which fit in an Excel file. */
  rows: Record<DownloadLevel, number>;
  /** Every score the run has, which are columns of the files. */
  scoreKeys: string[];
  weighting: Weighting;
};

const FILES: { level: DownloadLevel; title: string; description: string }[] = [
  { level: "posts", title: "Posts", description: "Each post's scores" },
  { level: "authors", title: "Authors", description: "Each author's mean scores" },
  { level: "populations", title: "Populations", description: "Each population's mean scores" },
];
const POPULATIONS_WEIGHTED: Record<Weighting, string> = {
  author: "Each population's mean of its authors, each counted once",
  post: "Each population's mean of its posts, each counted once",
};

/** Links to the run's scores as CSV and Excel files, per post, per author and per population. */
export function DownloadResults({
  projectId,
  runId,
  rows,
  scoreKeys,
  weighting,
}: DownloadResultsProps) {
  return (
    <SectionCard title="Download results">
      <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
        {FILES.map(({ level, title, description }) => (
          <DownloadFile
            key={level}
            title={title}
            description={level === "populations" ? POPULATIONS_WEIGHTED[weighting] : description}
            name={title.toLowerCase()}
            csvUrl={downloadUrl(projectId, runId, level, "csv", weighting)}
            excelUrl={downloadUrl(projectId, runId, level, "xlsx", weighting)}
            fitsInExcel={fitsInExcel(level, rows[level], scoreKeys)}
          />
        ))}
      </Box>
    </SectionCard>
  );
}
