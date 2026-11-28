import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { tokens } from "../../theme";

type StateLayoutProps = {
  /** `status` is announced politely; `alert` interrupts, for failures. */
  role: "status" | "alert";
  icon: React.ReactNode;
  title: string;
  description?: string;
  /** Under the text: a button, or the skeleton rows of a loading table. */
  children?: React.ReactNode;
};

/** The Figma State block: an icon, a title, a line of text and an optional action. Private to the State components. */
export function StateLayout({ role, icon, title, description, children }: StateLayoutProps) {
  return (
    <Box
      role={role}
      sx={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        textAlign: "center",
        gap: tokens.space.sm,
        py: tokens.space["2xl"],
      }}
    >
      {icon}
      <Typography variant="sectionTitle">{title}</Typography>
      {description && (
        <Typography variant="body" sx={{ color: "text.secondary" }}>
          {description}
        </Typography>
      )}
      {children}
    </Box>
  );
}
