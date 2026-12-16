import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";

import { SectionCard } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { downloadUrl, type DownloadLevel } from "../api";
import { MAX_XLSX_CELLS, fitsInExcel } from "../scores";

type DownloadResultsProps = {
  projectId: number;
  runId: number;
  /** How many rows each file has, to tell which fit in an Excel file. */
  rows: Record<DownloadLevel, number>;
  /** Every score the run has, which are columns of the files. */
  scoreKeys: string[];
};

const FILES: { level: DownloadLevel; title: string; description: string }[] = [
  { level: "posts", title: "Posts", description: "Each post's scores" },
  { level: "authors", title: "Authors", description: "Each author's mean scores" },
  {
    level: "populations",
    title: "Populations",
    description: "Each population's mean of its authors",
  },
];

/** Links to the run's scores as CSV and Excel files, per post, per author and per population. */
export function DownloadResults({ projectId, runId, rows, scoreKeys }: DownloadResultsProps) {
  return (
    <SectionCard title="Download results">
      <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
        {FILES.map(({ level, title, description }) => (
          <Box
            key={level}
            sx={{
              display: "flex",
              flexWrap: "wrap",
              alignItems: "center",
              justifyContent: "space-between",
              gap: tokens.space.sm,
            }}
          >
            <Box>
              <Typography variant="bodyStrong" component="p">
                {title}
              </Typography>
              <Typography variant="small" sx={{ color: "text.secondary" }}>
                {description}
              </Typography>
            </Box>
            <Box sx={{ display: "flex", alignItems: "center", gap: tokens.space.sm }}>
              <Button
                variant="outlined"
                component="a"
                href={downloadUrl(projectId, runId, level, "csv")}
                aria-label={`Download ${title.toLowerCase()} as CSV`}
              >
                CSV
              </Button>
              {fitsInExcel(level, rows[level], scoreKeys) ? (
                <Button
                  variant="outlined"
                  component="a"
                  href={downloadUrl(projectId, runId, level, "xlsx")}
                  aria-label={`Download ${title.toLowerCase()} as Excel`}
                >
                  Excel
                </Button>
              ) : (
                <Typography variant="small" sx={{ color: "text.secondary" }}>
                  Too large for an Excel file (over {MAX_XLSX_CELLS.toLocaleString("en-US")} cells).
                  Download it as CSV.
                </Typography>
              )}
            </Box>
          </Box>
        ))}
      </Box>
    </SectionCard>
  );
}
