import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { Link, NavLink } from "react-router";

import { tokens } from "../../theme";

// Layout sizes from the Figma kit's app shell (page "2 · Page templates").
const TOP_BAR_HEIGHT = 56;
const MENU_WIDTH = 232;

const GLOBAL_LINKS = [
  { label: "Projects", to: "/" },
  { label: "Questionnaire library", to: "/questionnaires" },
  { label: "Settings", to: "/settings" },
  { label: "Admin", to: "/admin" },
];

export type NavItem = {
  label: string;
  to: string;
  /** Orange count next to the label, e.g. running jobs on "Runs". */
  badgeCount?: number;
};

export type AppShellProps = {
  /** Shown as "Project: …" in the top bar; omit outside a project. */
  projectName?: string;
  /** The left menu; omit outside a project. The active item follows the URL. */
  navItems?: NavItem[];
  children: React.ReactNode;
};

/** The frame of every screen: the top bar, the project's left menu and the page. */
export function AppShell({ projectName, navItems, children }: AppShellProps) {
  return (
    <Box sx={{ display: "flex", flexDirection: "column", minHeight: "100vh" }}>
      <Box
        component="header"
        sx={{
          height: TOP_BAR_HEIGHT,
          flexShrink: 0,
          display: "flex",
          alignItems: "center",
          gap: tokens.space.md,
          px: tokens.space.lg,
          bgcolor: tokens.color.heading,
          color: "common.white",
        }}
      >
        <Box
          component={Link}
          to="/"
          sx={{
            display: "flex",
            alignItems: "center",
            gap: tokens.space.sm,
            color: "inherit",
            textDecoration: "none",
          }}
        >
          <Box
            aria-hidden
            sx={{
              width: tokens.space.lg,
              height: tokens.space.lg,
              borderRadius: tokens.radius.sm,
              bgcolor: "primary.main",
            }}
          />
          <Typography variant="sectionTitle" component="span" sx={{ color: "inherit" }}>
            Population Analysis
          </Typography>
        </Box>

        {projectName && (
          <Typography
            variant="bodyStrong"
            component="span"
            sx={{
              px: tokens.space.sm,
              py: tokens.space.xs,
              borderRadius: tokens.radius.sm,
              bgcolor: tokens.color.topbarControl,
            }}
          >
            Project: {projectName}
          </Typography>
        )}

        <Box
          component="nav"
          aria-label="Main"
          sx={{ ml: "auto", display: "flex", gap: tokens.space.lg }}
        >
          {GLOBAL_LINKS.map((link) => (
            <Typography
              key={link.to}
              variant="body"
              component={Link}
              to={link.to}
              sx={{
                color: "inherit",
                textDecoration: "none",
                "&:hover": { textDecoration: "underline" },
              }}
            >
              {link.label}
            </Typography>
          ))}
        </Box>
      </Box>

      <Box sx={{ flex: 1, display: "flex" }}>
        {navItems && (
          <Box
            component="nav"
            aria-label="Project"
            sx={{
              width: MENU_WIDTH,
              flexShrink: 0,
              display: "flex",
              flexDirection: "column",
              gap: 0.25,
              pt: tokens.space.md,
              borderRight: 1,
              borderColor: tokens.color.surfaceSecondary,
            }}
          >
            {navItems.map((item) => (
              <Box
                key={item.to}
                component={NavLink}
                to={item.to}
                sx={{
                  display: "flex",
                  alignItems: "center",
                  gap: tokens.space.sm,
                  px: tokens.space.md,
                  py: 1.25,
                  borderLeft: 4,
                  borderLeftColor: "transparent",
                  color: tokens.color.heading,
                  textDecoration: "none",
                  typography: "body",
                  "&:hover": { bgcolor: tokens.color.tableHeader },
                  "&.active": {
                    bgcolor: "primary.light",
                    borderLeftColor: "primary.main",
                    typography: "bodyStrong",
                  },
                }}
              >
                {item.label}
                {item.badgeCount !== undefined && (
                  <Box
                    component="span"
                    sx={{
                      ml: "auto",
                      px: tokens.space.sm,
                      borderRadius: tokens.radius.pill,
                      bgcolor: "primary.main",
                      color: "primary.contrastText",
                      typography: "small",
                      fontWeight: "fontWeightMedium",
                    }}
                  >
                    {item.badgeCount}
                  </Box>
                )}
              </Box>
            ))}
          </Box>
        )}

        <Box
          component="main"
          sx={{
            flex: 1,
            minWidth: 0,
            display: "flex",
            flexDirection: "column",
            gap: tokens.space.lg,
            pt: tokens.space.xl,
            pb: tokens.space.xl,
            px: tokens.space["2xl"],
          }}
        >
          {children}
        </Box>
      </Box>
    </Box>
  );
}
