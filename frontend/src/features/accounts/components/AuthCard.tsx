import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { FULL_VIEWPORT_HEIGHT, tokens } from "../../../design-system/theme";

const CARD_WIDTH = 420;

type AuthCardProps = {
  title: string;
  description: string;
  children: React.ReactNode;
};

/** The centred card of the pages outside the app shell: login and the first password change. */
export function AuthCard({ title, description, children }: AuthCardProps) {
  return (
    <Box
      sx={{
        ...FULL_VIEWPORT_HEIGHT,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        p: { xs: tokens.space.md, sm: 0 },
        bgcolor: tokens.color.tableHeader,
      }}
    >
      <Box
        sx={{
          width: CARD_WIDTH,
          maxWidth: "100%",
          display: "flex",
          flexDirection: "column",
          gap: tokens.space.lg,
          p: { xs: tokens.space.lg, sm: tokens.space.xl },
          border: 1,
          borderColor: tokens.color.surfaceSecondary,
          borderRadius: tokens.radius.lg,
          bgcolor: "background.paper",
          boxShadow: tokens.shadow.raised,
        }}
      >
        <Box sx={{ display: "flex", alignItems: "center", gap: tokens.space.sm }}>
          <Box
            aria-hidden
            sx={{
              width: tokens.space.lg,
              height: tokens.space.lg,
              borderRadius: tokens.radius.sm,
              bgcolor: "primary.main",
            }}
          />
          <Typography variant="sectionTitle" component="span">
            Population Analysis
          </Typography>
        </Box>
        <Box>
          <Typography variant="pageTitle">{title}</Typography>
          <Typography variant="body" sx={{ color: "text.secondary", mt: tokens.space.xs }}>
            {description}
          </Typography>
        </Box>
        {children}
      </Box>
    </Box>
  );
}
