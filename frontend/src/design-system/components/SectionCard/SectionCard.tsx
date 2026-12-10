import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

export type SectionCardProps = {
  title: string;
  /** One line under the title, e.g. how a chart is computed. */
  description?: string;
  /** Red title and border, for a "Danger zone". */
  danger?: boolean;
  children: React.ReactNode;
};

/** The kit's Card · Content: a titled box that groups one part of a page. */
export function SectionCard({ title, description, danger, children }: SectionCardProps) {
  return (
    <Box
      component="section"
      sx={{
        display: "flex",
        flexDirection: "column",
        gap: tokens.space.md,
        p: { xs: tokens.space.md, sm: tokens.space.lg },
        border: 1,
        borderColor: danger ? "error.main" : tokens.color.surfaceSecondary,
        borderRadius: tokens.radius.md,
        bgcolor: "background.paper",
        minWidth: 0,
      }}
    >
      <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.xs }}>
        <Typography variant="sectionTitle" sx={danger ? { color: "error.main" } : undefined}>
          {title}
        </Typography>
        {description && (
          <Typography variant="small" sx={{ color: "text.secondary" }}>
            {description}
          </Typography>
        )}
      </Box>
      {children}
    </Box>
  );
}
