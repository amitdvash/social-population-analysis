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
  },
  space: {
    xs: 4,
    sm: 8,
    md: 16,
    lg: 24,
    xl: 32,
    "2xl": 40,
  },
  radius: {
    sm: 6,
    md: 8,
    lg: 12,
    pill: 999,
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
    success: { main: tokens.color.success, light: tokens.color.successTint },
    warning: { main: tokens.color.warning, light: tokens.color.warningTint },
    error: { main: tokens.color.error, light: tokens.color.errorTint },
    info: { main: tokens.color.info, light: tokens.color.infoTint },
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
      disabledBackground: tokens.color.disabled,
    },
  },
  typography: {
    fontFamily: '"Open Sans", sans-serif',
    pageTitle: {
      fontFamily: '"Open Sans", sans-serif',
      fontWeight: 700,
      fontSize: 24,
      lineHeight: "32px",
    },
    sectionTitle: {
      fontFamily: '"Open Sans", sans-serif',
      fontWeight: 600,
      fontSize: 18,
      lineHeight: "26px",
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
  spacing: [
    0,
    tokens.space.xs,
    tokens.space.sm,
    tokens.space.md,
    tokens.space.lg,
    tokens.space.xl,
    tokens.space["2xl"],
  ],
  shape: {
    borderRadius: tokens.radius.sm,
  },
});
