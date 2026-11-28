import Box from "@mui/material/Box";
import SvgIcon from "@mui/material/SvgIcon";

import { tokens } from "../../theme";
import { StateLayout } from "../StateLayout/StateLayout";

export type EmptyStateProps = {
  title: string;
  description: string;
  /** What the user can do about it, usually the screen's primary button. */
  action?: React.ReactNode;
};

/** Shown instead of a list or table that has nothing to show yet. */
export function EmptyState({ title, description, action }: EmptyStateProps) {
  return (
    <StateLayout
      role="status"
      title={title}
      description={description}
      icon={
        <SvgIcon
          aria-hidden
          fill="none"
          stroke="currentColor"
          strokeWidth={1.5}
          strokeLinejoin="round"
          sx={{ fontSize: 48, fill: "none", color: "divider" }}
        >
          <path d="M4 13 6.5 5h11L20 13v6H4zM4 13h4.5a3.5 3.5 0 0 0 7 0H20" />
        </SvgIcon>
      }
    >
      {action && <Box sx={{ mt: tokens.space.sm }}>{action}</Box>}
    </StateLayout>
  );
}
