import { createTheme } from "@mui/material/styles";

/**
 * Direct transcription of the Figma kit's variables (page 3 · Foundations).
 * Keep names in sync with Figma: colour/accent-dark -> tokens.color.accentDark.
 */
export const tokens = {
  color: {
    accent: "#f7941e",
    accentDark: "#f37421",
    accentTint: "#fef0df",
    heading: "#58595b",
    text: "#2b2c2e",
    textSecondary: "#828487",
    border: "#9b9da0",
    surfaceSecondary: "#cfd6da",
    tableHeader: "#eef1f3",
    surface: "#ffffff",
    topbarControl: "#6d6e70",
    success: "#2e7d32",
    successTint: "#e8f5e9",
    warning: "#a35200",
    warningTint: "#fff4e5",
    error: "#d32f2f",
    errorTint: "#fdecea",
    info: "#0277bd",
    infoTint: "#e5f6fd",
    disabled: "#e4e7e9",
    textDisabled: "#a7a9ac",
    overlay: "#2b2c2e",
    errorDark: "#b3261e",
  },
  space: {
    xs: "4px",
    sm: "8px",
    md: "16px",
    lg: "24px",
    xl: "32px",
    "2xl": "40px",
  },
  radius: {
    sm: "6px",
    md: "8px",
    lg: "12px",
    pill: "999px",
  },
  shadow: {
    raised: "0 4px 16px #2b2b2e29",
  },
} as const;

declare module "@mui/material/styles" {
  interface TypographyVariants {
    pageTitle: React.CSSProperties;
    sectionTitle: React.CSSProperties;
    body: React.CSSProperties;
    bodyStrong: React.CSSProperties;
    small: React.CSSProperties;
    label: React.CSSProperties;
  }
  interface TypographyVariantsOptions {
    pageTitle?: React.CSSProperties;
    sectionTitle?: React.CSSProperties;
    body?: React.CSSProperties;
    bodyStrong?: React.CSSProperties;
    small?: React.CSSProperties;
    label?: React.CSSProperties;
  }
}

declare module "@mui/material/Typography" {
  interface TypographyPropsVariantOverrides {
    pageTitle: true;
    sectionTitle: true;
    body: true;
    bodyStrong: true;
    small: true;
    label: true;
    // The kit has six text styles; MUI's own variants are off so they can't be used by mistake.
    h1: false;
    h2: false;
    h3: false;
    h4: false;
    h5: false;
    h6: false;
    subtitle1: false;
    subtitle2: false;
    body1: false;
    body2: false;
    caption: false;
    overline: false;
  }
}

export const theme = createTheme({
  palette: {
    primary: {
      main: tokens.color.accent,
      dark: tokens.color.accentDark,
      light: tokens.color.accentTint,
      // Design rule: text on orange is always dark. White on orange is unreadable,
      // so this overrides MUI's own contrast calculation.
      contrastText: tokens.color.text,
    },
    // The Figma *-tint colours are page backgrounds, not lighter shades of main, so
    // they stay out of MUI's `light` slot: MUI derives Alert's text and background
    // from `light` and would compute washed-out greys from a tint. Components that
    // want a tint take it from tokens directly.
    success: { main: tokens.color.success },
    warning: { main: tokens.color.warning },
    error: { main: tokens.color.error, dark: tokens.color.errorDark },
    info: { main: tokens.color.info },
    text: {
      primary: tokens.color.text,
      secondary: tokens.color.textSecondary,
      disabled: tokens.color.textDisabled,
    },
    divider: tokens.color.border,
    background: {
      default: tokens.color.surface,
      paper: tokens.color.surface,
    },
    action: {
      disabled: tokens.color.textDisabled,
      disabledBackground: tokens.color.disabled,
    },
  },
  typography: {
    fontFamily: '"Open Sans", sans-serif',
    // Only 400/600/700 are bundled (main.tsx), so MUI's medium weight points at
    // SemiBold instead of the default 500, which has no face to load.
    fontWeightMedium: 600,
    pageTitle: {
      fontFamily: '"Open Sans", sans-serif',
      fontWeight: 700,
      fontSize: 24,
      lineHeight: "32px",
      color: tokens.color.heading,
    },
    sectionTitle: {
      fontFamily: '"Open Sans", sans-serif',
      fontWeight: 600,
      fontSize: 18,
      lineHeight: "26px",
      color: tokens.color.heading,
    },
    body: {
      fontFamily: '"Open Sans", sans-serif',
      fontWeight: 400,
      fontSize: 14,
      lineHeight: "20px",
    },
    bodyStrong: {
      fontFamily: '"Open Sans", sans-serif',
      fontWeight: 600,
      fontSize: 14,
      lineHeight: "20px",
    },
    small: {
      fontFamily: '"Open Sans", sans-serif',
      fontWeight: 400,
      fontSize: 12,
      lineHeight: "16px",
    },
    label: {
      fontFamily: '"Open Sans", sans-serif',
      fontWeight: 700,
      fontSize: 12,
      lineHeight: "16px",
      letterSpacing: 0.8,
      textTransform: "uppercase",
    },
  },
  // The 8 px grid as a base unit, so every Figma space token is a whole or half step:
  // xs=0.5, sm=1, md=2, lg=3, xl=4, 2xl=5. An array here would make spacing index-based
  // and break MUI's own fractional calls, e.g. DataGrid's spacing(0.5).
  spacing: Number.parseInt(tokens.space.sm, 10),
  shape: {
    borderRadius: tokens.radius.sm,
  },
  components: {
    // The kit's four buttons: Primary (contained), Secondary (outlined), Text and Danger
    // (contained, colour="error"). All share one size and the Body strong text style.
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        // The text is the Body strong style, taken from the theme so the two can't drift apart.
        root: ({ theme }) => ({
          ...theme.typography.bodyStrong,
          padding: `${tokens.space.sm} ${tokens.space.md}`,
          gap: tokens.space.sm,
          textTransform: "none",
        }),
      },
      variants: [
        {
          props: { variant: "outlined", color: "primary" },
          style: {
            color: tokens.color.heading,
            borderColor: tokens.color.border,
            backgroundColor: tokens.color.surface,
            "&:hover": {
              backgroundColor: tokens.color.tableHeader,
              borderColor: tokens.color.border,
            },
            "&.Mui-disabled": { borderColor: tokens.color.disabled },
          },
        },
        {
          props: { variant: "text", color: "primary" },
          style: {
            color: tokens.color.heading,
            "&:hover": { backgroundColor: tokens.color.tableHeader },
          },
        },
      ],
    },
    MuiTypography: {
      defaultProps: {
        variantMapping: {
          pageTitle: "h1",
          sectionTitle: "h2",
          body: "p",
          bodyStrong: "p",
          small: "p",
          label: "span",
        },
      },
    },
  },
});
