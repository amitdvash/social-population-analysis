import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";

import { DataTable, StatCard, StatusBadge } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import type { IngestionReport, RejectionReason } from "../api";
import { StepIntro } from "./StepIntro";

// The Card · Stat width in the Figma screen.
const STAT_CARD_WIDTH = 240;

const REASON_LABELS: Record<RejectionReason, string> = {
  unknown_author: "Author not found",
  empty_text: "Text is empty",
  invalid_timestamp: "Timestamp can't be read",
  duplicate_id: "Duplicate id",
  missing_post_id: "Post id is missing",
  missing_author_id: "Author id is missing",
};

type ReasonRow = { reason: RejectionReason; authors?: number; posts?: number };

const formatCount = (count: number) => count.toLocaleString("en-US");
const formatOptionalCount = (count: number | undefined) =>
  count === undefined ? "—" : formatCount(count);
const percentOf = (part: number, whole: number) => `${((part / whole) * 100).toFixed(1)}%`;

const columns: GridColDef<ReasonRow>[] = [
  {
    field: "reason",
    headerName: "Reason",
    flex: 1,
    renderCell: ({ row }) => (
      <Typography
        variant="bodyStrong"
        sx={{ display: "flex", alignItems: "center", height: "100%" }}
      >
        {REASON_LABELS[row.reason]}
      </Typography>
    ),
  },
  { field: "authors", headerName: "Authors", width: 140, valueFormatter: formatOptionalCount },
  { field: "posts", headerName: "Posts", width: 160, valueFormatter: formatOptionalCount },
];

/** `value` is null for the authors with no population; no real value is ever empty. */
type PopulationRow = { value: string | null; authors: number; share: string };

const populationColumns: GridColDef<PopulationRow>[] = [
  {
    field: "value",
    headerName: "Population",
    flex: 1,
    renderCell: ({ row }) => (
      <Typography
        variant="bodyStrong"
        sx={{ display: "flex", alignItems: "center", height: "100%" }}
      >
        {row.value ?? "No population"}
      </Typography>
    ),
  },
  { field: "authors", headerName: "Authors", width: 140, valueFormatter: formatCount },
  { field: "share", headerName: "Share", width: 160 },
];

function populationRows(report: IngestionReport): PopulationRow[] | null {
  if (report.population_counts === null || report.authors_without_population === null) {
    return null;
  }
  const counts: [string | null, number][] = Object.entries(report.population_counts).sort(
    ([a], [b]) => a.localeCompare(b),
  );
  counts.push([null, report.authors_without_population]);
  return counts.map(([value, authors]) => ({
    value,
    authors,
    share: percentOf(authors, report.authors_kept),
  }));
}

type IngestionReportStepProps = {
  report: IngestionReport;
  authorsFileName: string;
  postsFileName: string;
};

/** Step 3 of the upload: what ingestion kept and rejected, and why. */
export function IngestionReportStep({
  report,
  authorsFileName,
  postsFileName,
}: IngestionReportStepProps) {
  const rejected =
    report.authors_read - report.authors_kept + report.posts_read - report.posts_kept;
  const reasons = Object.keys(REASON_LABELS) as RejectionReason[];
  const rows: ReasonRow[] = reasons
    .map((reason) => ({
      reason,
      authors: report.rejected_authors[reason],
      posts: report.rejected_posts[reason],
    }))
    .filter((row) => row.authors !== undefined || row.posts !== undefined);
  const populations = populationRows(report);

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}>
      <StepIntro
        title="Ingestion report"
        description="Your dataset is saved. Here is what was kept and what was rejected, and why."
      />
      <Box
        sx={{
          display: "grid",
          gridTemplateColumns: `repeat(auto-fill, ${STAT_CARD_WIDTH}px)`,
          gap: tokens.space.md,
        }}
      >
        <StatCard
          label="Authors read"
          value={report.authors_read}
          caption={`in ${authorsFileName}`}
        />
        <StatCard
          label="Authors kept"
          value={report.authors_kept}
          caption={`${percentOf(report.authors_kept, report.authors_read)} of authors read`}
        />
        <StatCard label="Posts read" value={report.posts_read} caption={`in ${postsFileName}`} />
        <StatCard
          label="Posts kept"
          value={report.posts_kept}
          caption={`${percentOf(report.posts_kept, report.posts_read)} of posts read`}
        />
      </Box>
      <Box sx={{ display: "flex", alignItems: "center", gap: tokens.space.sm }}>
        <Typography variant="bodyStrong" sx={{ color: tokens.color.heading }}>
          Result
        </Typography>
        {rejected > 0 ? (
          <StatusBadge
            status="doneWithSkipped"
            label={`Done · ${formatCount(rejected)} rows rejected`}
          />
        ) : (
          <StatusBadge status="done" />
        )}
      </Box>
      {populations && (
        <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.sm }}>
          <Typography variant="bodyStrong" component="h3" sx={{ color: tokens.color.heading }}>
            Authors per population
          </Typography>
          <DataTable
            rows={populations}
            columns={populationColumns}
            getRowId={(row) => row.value ?? ""}
          />
        </Box>
      )}
      {rows.length > 0 && (
        <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.sm }}>
          <Typography variant="bodyStrong" component="h3" sx={{ color: tokens.color.heading }}>
            Why rows were rejected
          </Typography>
          <DataTable rows={rows} columns={columns} getRowId={(row) => row.reason} />
        </Box>
      )}
    </Box>
  );
}
