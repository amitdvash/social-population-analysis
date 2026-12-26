import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { Fragment } from "react";
import { Link } from "react-router";

import { tokens } from "../../theme";

export type Breadcrumb = { label: string; to?: string };

export type PageHeaderProps = {
  /** The pages above this one, e.g. Runs / this run; the last has no link. */
  breadcrumbs?: Breadcrumb[];
  /** The page's only h1. */
  title: string;
  /** One line under the title. */
  description?: string;
  /** At most one primary Button, right-aligned. */
  action?: React.ReactNode;
};

/** Title, optional description and the page's main action, at the top of every page. */
export function PageHeader({ breadcrumbs, title, description, action }: PageHeaderProps) {
  return (
    <Box
      sx={{
        display: "flex",
        flexWrap: { xs: "wrap", md: "nowrap" },
        alignItems: "center",
        gap: tokens.space.md,
      }}
    >
      {/* On a phone the title takes the whole row and the action goes below it. */}
      <Box
        sx={{ flex: 1, minWidth: 0, flexBasis: { xs: "100%", sm: 0 }, overflowWrap: "anywhere" }}
      >
        {breadcrumbs && (
          <Typography
            variant="small"
            component="nav"
            aria-label="Breadcrumb"
            sx={{ color: "text.secondary", mb: tokens.space.sm }}
          >
            {breadcrumbs.map((crumb, index) => (
              <Fragment key={crumb.label}>
                {index > 0 && " / "}
                {crumb.to ? (
                  <Box component={Link} to={crumb.to} sx={{ color: "inherit" }}>
                    {crumb.label}
                  </Box>
                ) : (
                  crumb.label
                )}
              </Fragment>
            ))}
          </Typography>
        )}
        <Typography variant="pageTitle">{title}</Typography>
        {description && (
          <Typography variant="body" sx={{ color: "text.secondary", mt: tokens.space.xs }}>
            {description}
          </Typography>
        )}
      </Box>
      {action}
    </Box>
  );
}
