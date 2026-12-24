import Box from "@mui/material/Box";
import ButtonBase from "@mui/material/ButtonBase";
import Drawer from "@mui/material/Drawer";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import { useTheme } from "@mui/material/styles";
import SvgIcon from "@mui/material/SvgIcon";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import useMediaQuery from "@mui/material/useMediaQuery";
import { useState } from "react";
import { Link, NavLink } from "react-router";

import { FULL_VIEWPORT_HEIGHT, TOUCH_TARGET_SIZE, tokens } from "../../theme";
import { PopulationsMark } from "../PopulationsMark/PopulationsMark";

// Layout sizes from the Figma kit's app shell (page "2 · Page templates").
const TOP_BAR_HEIGHT = 56;
const MENU_WIDTH = 232;
const AVATAR_SIZE = 28;
const LOGO_MARK_SIZE = 20;

// Out of sight on the narrowest screens, but still read by screen readers.
const HIDDEN_BELOW_SM = {
  position: { xs: "absolute", sm: "static" },
  width: { xs: "1px", sm: "auto" },
  height: { xs: "1px", sm: "auto" },
  overflow: { xs: "hidden", sm: "visible" },
  clipPath: { xs: "inset(50%)", sm: "none" },
  whiteSpace: "nowrap",
} as const;

const GLOBAL_LINKS = [
  { label: "Projects", to: "/" },
  { label: "Settings", to: "/settings" },
  { label: "Admin", to: "/admin", adminOnly: true },
];

export type NavItem = {
  label: string;
  to: string;
  /** Orange count next to the label, e.g. running jobs on "Runs". */
  badgeCount?: number;
  /** Active only on exactly `to`, not its sub-pages, e.g. a project's Statistics. */
  end?: boolean;
};

export type AppShellUser = {
  /** As the top bar shows it, e.g. the first name. */
  name: string;
  /** Shows the Admin link. */
  isAdmin: boolean;
  onLogOut: () => void;
};

// Respects the notch and home indicator on phones; 0 everywhere else.
const SAFE_AREA = {
  top: "env(safe-area-inset-top)",
  bottom: "env(safe-area-inset-bottom)",
  left: "env(safe-area-inset-left)",
  right: "env(safe-area-inset-right)",
};

const MENU_ICON_PATH = "M3 18h18v-2H3zm0-5h18v-2H3zm0-7v2h18V6z";
const LOG_OUT_ICON_PATH =
  "m17 7-1.41 1.41L18.17 11H8v2h10.17l-2.58 2.58L17 17l5-5zM4 5h8V3H4c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h8v-2H4z";

export type AppShellProps = {
  /** Shown as "Project: …" in the top bar; omit outside a project. */
  projectName?: string;
  /** The projects the switcher next to the project name opens, e.g. the user's projects. */
  projectLinks?: { label: string; to: string }[];
  /** The logged-in user, shown with a Log out button at the right of the top bar. */
  user?: AppShellUser;
  /** The left menu; omit outside a project. The active item follows the URL. */
  navItems?: NavItem[];
  /** Shown in the top bar before the links, e.g. an upload in progress; render nothing when idle. */
  status?: React.ReactNode;
  children: React.ReactNode;
};

type MenuLink = { label: string; to: string; badgeCount?: number; end?: boolean };

/** The left menu's items; on a phone also the global links, inside the drawer. */
function MenuLinks({
  label,
  links,
  onNavigate,
}: {
  label: string;
  links: MenuLink[];
  onNavigate?: () => void;
}) {
  return (
    <Box
      component="nav"
      aria-label={label}
      sx={{ display: "flex", flexDirection: "column", gap: 0.25, pt: tokens.space.md }}
    >
      {links.map((item) => (
        <Box
          key={item.to}
          component={NavLink}
          to={item.to}
          end={item.end}
          onClick={onNavigate}
          sx={{
            display: "flex",
            alignItems: "center",
            gap: tokens.space.sm,
            px: tokens.space.md,
            py: 1.25,
            minHeight: { xs: TOUCH_TARGET_SIZE, md: "auto" },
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
  );
}

/**
 * The frame of every screen: the top bar, the project's left menu and the page. Below the
 * `md` breakpoint the left menu and the global links move into a drawer behind a menu button.
 */
export function AppShell({
  projectName,
  projectLinks,
  user,
  navItems,
  status,
  children,
}: AppShellProps) {
  const [switcherAnchor, setSwitcherAnchor] = useState<HTMLElement | null>(null);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  // noSsr: decide on the first render, so a phone never flashes the desktop menu.
  const isPhone = useMediaQuery(useTheme().breakpoints.down("md"), { noSsr: true });
  const globalLinks = GLOBAL_LINKS.filter((link) => !link.adminOnly || user?.isAdmin);
  const closeDrawer = () => setIsDrawerOpen(false);
  // A drawer left open when the screen grows past md would open again by itself when it
  // shrinks back (a tablet rotated twice). Reset during render, as React recommends.
  if (!isPhone && isDrawerOpen) setIsDrawerOpen(false);

  return (
    <Box sx={{ display: "flex", flexDirection: "column", ...FULL_VIEWPORT_HEIGHT }}>
      <Box
        component="header"
        sx={{
          height: `calc(${TOP_BAR_HEIGHT}px + ${SAFE_AREA.top})`,
          flexShrink: 0,
          display: "flex",
          alignItems: "center",
          gap: { xs: tokens.space.sm, md: tokens.space.md },
          pt: SAFE_AREA.top,
          pl: {
            xs: `max(${tokens.space.sm}, ${SAFE_AREA.left})`,
            md: `max(${tokens.space.lg}, ${SAFE_AREA.left})`,
          },
          pr: {
            xs: `max(${tokens.space.sm}, ${SAFE_AREA.right})`,
            md: `max(${tokens.space.lg}, ${SAFE_AREA.right})`,
          },
          bgcolor: tokens.color.heading,
          color: "common.white",
        }}
      >
        {isPhone && (
          <ButtonBase
            aria-label="Open menu"
            aria-expanded={isDrawerOpen}
            onClick={() => setIsDrawerOpen(true)}
            sx={{
              width: TOUCH_TARGET_SIZE,
              height: TOUCH_TARGET_SIZE,
              flexShrink: 0,
              borderRadius: tokens.radius.sm,
              "&:focus-visible": { outline: `2px solid ${tokens.color.accent}` },
            }}
          >
            <SvgIcon aria-hidden>
              <path d={MENU_ICON_PATH} />
            </SvgIcon>
          </ButtonBase>
        )}

        <Box
          component={Link}
          to="/"
          aria-label="Population Analysis"
          sx={{
            display: "flex",
            alignItems: "center",
            flexShrink: 0,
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
              color: "common.white",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <PopulationsMark sx={{ fontSize: LOGO_MARK_SIZE }} />
          </Box>
          <Typography
            variant="sectionTitle"
            component="span"
            sx={{ color: "inherit", display: { xs: "none", sm: "inline" } }}
          >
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
                minWidth: 0,
                minHeight: { xs: TOUCH_TARGET_SIZE, md: "auto" },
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
              <Box
                component="span"
                sx={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
              >
                Project: {projectName}
              </Box>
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

        {/* Pushes the links and the user menu to the right, with or without a status. */}
        <Box sx={{ ml: "auto", display: "flex", minWidth: 0 }}>{status}</Box>

        {!isPhone && (
          <Box component="nav" aria-label="Main" sx={{ display: "flex", gap: tokens.space.lg }}>
            {globalLinks.map((link) => (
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
        )}

        {user && (
          <>
            <Box
              sx={{ display: "flex", alignItems: "center", flexShrink: 0, gap: tokens.space.sm }}
            >
              <Typography
                aria-hidden
                variant="bodyStrong"
                component="span"
                sx={{
                  width: AVATAR_SIZE,
                  height: AVATAR_SIZE,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  borderRadius: "50%",
                  bgcolor: "primary.main",
                  color: "primary.contrastText",
                }}
              >
                {user.name.charAt(0).toUpperCase()}
              </Typography>
              <Typography variant="bodyStrong" component="span" sx={HIDDEN_BELOW_SM}>
                {user.name}
              </Typography>
            </Box>
            <Tooltip title="Log out">
              <ButtonBase
                aria-label="Log out"
                onClick={user.onLogOut}
                sx={{
                  width: { xs: TOUCH_TARGET_SIZE, md: AVATAR_SIZE },
                  height: { xs: TOUCH_TARGET_SIZE, md: AVATAR_SIZE },
                  flexShrink: 0,
                  borderRadius: tokens.radius.sm,
                  "&:focus-visible": { outline: `2px solid ${tokens.color.accent}` },
                }}
              >
                <SvgIcon aria-hidden fontSize="small">
                  <path d={LOG_OUT_ICON_PATH} />
                </SvgIcon>
              </ButtonBase>
            </Tooltip>
          </>
        )}
      </Box>

      {isPhone && (
        <Drawer
          open={isDrawerOpen}
          onClose={closeDrawer}
          slotProps={{
            paper: {
              sx: {
                width: MENU_WIDTH,
                pt: SAFE_AREA.top,
                pb: SAFE_AREA.bottom,
                pl: SAFE_AREA.left,
              },
            },
          }}
        >
          {navItems && <MenuLinks label="Project" links={navItems} onNavigate={closeDrawer} />}
          <MenuLinks label="Main" links={globalLinks} onNavigate={closeDrawer} />
        </Drawer>
      )}

      <Box sx={{ flex: 1, display: "flex" }}>
        {navItems && !isPhone && (
          <Box
            sx={{
              width: MENU_WIDTH,
              flexShrink: 0,
              borderRight: 1,
              borderColor: tokens.color.surfaceSecondary,
            }}
          >
            <MenuLinks label="Project" links={navItems} />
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
            pt: { xs: tokens.space.lg, md: tokens.space.xl },
            pb: `calc(${tokens.space.xl} + ${SAFE_AREA.bottom})`,
            pl: {
              xs: `max(${tokens.space.md}, ${SAFE_AREA.left})`,
              md: tokens.space["2xl"],
            },
            pr: {
              xs: `max(${tokens.space.md}, ${SAFE_AREA.right})`,
              md: tokens.space["2xl"],
            },
          }}
        >
          {children}
        </Box>
      </Box>
    </Box>
  );
}
