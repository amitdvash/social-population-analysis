import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

export type PageHeaderProps = {
  /** The page's only h1. */
  title: string;
  /** One line under the title. */
  description?: string;
  /** At most one primary Button, right-aligned. */
  action?: React.ReactNode;
};

/** Title, optional description and the page's main action, at the top of every page. */
export function PageHeader({ title, description, action }: PageHeaderProps) {
  return (
    <Box sx={{ display: "flex", alignItems: "center", gap: `${tokens.space.md}px` }}>
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Typography variant="pageTitle" sx={{ color: tokens.color.heading }}>
          {title}
        </Typography>
        {description && (
          <Typography variant="body" sx={{ color: "text.secondary", mt: `${tokens.space.xs}px` }}>
            {description}
          </Typography>
        )}
      </Box>
      {action}
    </Box>
  );
}
