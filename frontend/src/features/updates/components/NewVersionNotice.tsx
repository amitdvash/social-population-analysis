import Box from "@mui/material/Box";
import MuiLink from "@mui/material/Link";
import { Link, useLocation } from "react-router";

import { Callout } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { useUpdate } from "../api";

const VERSION_PAGE = "/admin/version";

/** Tells an admin that a newer version is out; the Version page says how to install it. */
export function NewVersionNotice() {
  const { load, isOff } = useUpdate();
  const { pathname } = useLocation();

  // A release that loaded before the notice was turned off is still in the cache.
  if (isOff || load.state !== "done" || load.data.release === null || pathname === VERSION_PAGE)
    return null;
  return (
    <Box role="status" sx={{ mb: tokens.space.md }}>
      <Callout>
        Version {load.data.release.version} is available.{" "}
        <MuiLink component={Link} to={VERSION_PAGE} color="inherit">
          See what is new and how to install it
        </MuiLink>
      </Callout>
    </Box>
  );
}
