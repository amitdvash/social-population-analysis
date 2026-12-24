import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";

import { tokens } from "../design-system/theme";
import { MAX_XLSX_CELLS } from "./excel";

type DownloadFileProps = {
  title: string;
  description: string;
  /** What the links download, for screen readers: "Download {name} as CSV". */
  name: string;
  csvUrl: string;
  excelUrl: string;
  fitsInExcel: boolean;
};

/** What a file of results holds, with links to it as CSV and, unless it is too large, Excel. */
export function DownloadFile({
  title,
  description,
  name,
  csvUrl,
  excelUrl,
  fitsInExcel,
}: DownloadFileProps) {
  return (
    <Box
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
          href={csvUrl}
          aria-label={`Download ${name} as CSV`}
        >
          CSV
        </Button>
        {fitsInExcel ? (
          <Button
            variant="outlined"
            component="a"
            href={excelUrl}
            aria-label={`Download ${name} as Excel`}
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
  );
}
