import Button from "@mui/material/Button";
import { Link } from "react-router";

import { EmptyState } from "../design-system";

/** Shown instead of a page the user is not allowed to open. */
export function NoAccess({ description }: { description: string }) {
  return (
    <EmptyState
      title="No access"
      description={description}
      action={
        <Button variant="outlined" component={Link} to="/">
          Back to Projects
        </Button>
      }
    />
  );
}
