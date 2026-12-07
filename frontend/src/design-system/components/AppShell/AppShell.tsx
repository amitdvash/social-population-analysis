import Box from "@mui/material/Box";
import ButtonBase from "@mui/material/ButtonBase";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Link, NavLink } from "react-router";

import { tokens } from "../../theme";

// Layout sizes from the Figma kit's app shell (page "2 · Page templates").
const TOP_BAR_HEIGHT = 56;
const MENU_WIDTH = 232;
const AVATAR_SIZE = 28;

const GLOBAL_LINKS = [
  { label: "Projects", to: "/" },
  { label: "Questionnaire library", to: "/questionnaires" },
  { label: "Settings", to: "/settings" },
  { label: "Admin", to: "/admin", adminOnly: true },
];

export type NavItem = {
  label: string;
  to: string;
  /** Orange count next to the label, e.g. running jobs on "Runs". */
  badgeCount?: number;
  /** Active only on exactly `to`, not its sub-pages, e.g. a project's Overview. */
  end?: boolean;
};

export type AppShellUser = {
  /** As the top bar shows it, e.g. the first name. */
  name: string;
  /** Shows the Admin link. */
  isAdmin: boolean;
  onLogOut: () => void;
};

export type AppShellProps = {
  /** Shown as "Project: …" in the top bar; omit outside a project. */
  projectName?: string;
  /** The projects the switcher next to the project name opens, e.g. the user's projects. */
  projectLinks?: { label: string; to: string }[];
  /** The logged-in user, shown at the right of the top bar; clicking it opens Log out. */
  user?: AppShellUser;
  /** The left menu; omit outside a project. The active item follows the URL. */
  navItems?: NavItem[];
  children: React.ReactNode;
};

/** The frame of every screen: the top bar, the project's left menu and the page. */
export function AppShell({ projectName, projectLinks, user, navItems, children }: AppShellProps) {
  const [switcherAnchor, setSwitcherAnchor] = useState<HTMLElement | null>(null);
  const [userMenuAnchor, setUserMenuAnchor] = useState<HTMLElement | null>(null);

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
          <>
            <ButtonBase
              aria-haspopup="menu"
              aria-expanded={switcherAnchor !== null}
              disabled={!projectLinks}
              onClick={(event) => setSwitcherAnchor(event.currentTarget)}
              sx={{
                px: tokens.space.sm,
                py: tokens.space.xs,
                gap: tokens.space.xs,
                borderRadius: tokens.radius.sm,
                bgcolor: tokens.color.topbarControl,
                typography: "bodyStrong",
                "&.Mui-disabled": { color: "inherit" },
                "&:focus-visible": { outline: `2px solid ${tokens.color.accent}` },
              }}
            >
              Project: {projectName}
              {projectLinks && <span aria-hidden>▾</span>}
            </ButtonBase>
            {projectLinks && (
              <Menu
                anchorEl={switcherAnchor}
                open={switcherAnchor !== null}
                onClose={() => setSwitcherAnchor(null)}
              >
                {projectLinks.map((project) => (
                  <MenuItem
                    key={project.to}
                    component={Link}
                    to={project.to}
                    selected={project.label === projectName}
                    onClick={() => setSwitcherAnchor(null)}
                  >
                    {project.label}
                  </MenuItem>
                ))}
              </Menu>
            )}
          </>
        )}

        <Box
          component="nav"
          aria-label="Main"
          sx={{ ml: "auto", display: "flex", gap: tokens.space.lg }}
        >
          {GLOBAL_LINKS.filter((link) => !link.adminOnly || user?.isAdmin).map((link) => (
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

        {user && (
          <>
            <ButtonBase
              aria-haspopup="menu"
              aria-expanded={userMenuAnchor !== null}
              onClick={(event) => setUserMenuAnchor(event.currentTarget)}
              sx={{
                gap: tokens.space.sm,
                borderRadius: tokens.radius.sm,
                "&:focus-visible": { outline: `2px solid ${tokens.color.accent}` },
              }}
            >
              <Box
                aria-hidden
                sx={{
                  width: AVATAR_SIZE,
                  height: AVATAR_SIZE,
                  borderRadius: "50%",
                  bgcolor: tokens.color.surfaceSecondary,
                }}
              />
              <Typography variant="bodyStrong" component="span">
                {user.name}
              </Typography>
            </ButtonBase>
            <Menu
              anchorEl={userMenuAnchor}
              open={userMenuAnchor !== null}
              onClose={() => setUserMenuAnchor(null)}
            >
              <MenuItem
                onClick={() => {
                  setUserMenuAnchor(null);
                  user.onLogOut();
                }}
              >
                Log out
              </MenuItem>
            </Menu>
          </>
        )}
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
                end={item.end}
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
