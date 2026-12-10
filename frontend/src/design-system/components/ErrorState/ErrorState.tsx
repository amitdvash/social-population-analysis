import Button from "@mui/material/Button";
import SvgIcon from "@mui/material/SvgIcon";

import { tokens } from "../../theme";
import { StateLayout } from "../StateLayout/StateLayout";

export type ErrorStateProps = {
  title?: string;
  /** What failed and what the user can do about it. */
  description: string;
  /** Leave it out when trying again can't help, e.g. a name that is taken. */
  onRetry?: () => void;
};

/** Shown when a screen's data could not be loaded. */
export function ErrorState({
  title = "Couldn't load this page",
  description,
  onRetry,
}: ErrorStateProps) {
  return (
    <StateLayout
      role="alert"
      title={title}
      description={description}
      icon={
        <SvgIcon aria-hidden sx={{ fontSize: 48, color: "error.main" }}>
          <path d="M11 15h2v2h-2zm0-8h2v6h-2zm.99-5C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2zM12 20c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8z" />
        </SvgIcon>
      }
    >
      {onRetry && (
        <Button variant="outlined" onClick={onRetry} sx={{ mt: tokens.space.sm }}>
          Try again
        </Button>
      )}
    </StateLayout>
  );
}
