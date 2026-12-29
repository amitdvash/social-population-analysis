import MuiLink from "@mui/material/Link";
import { Link } from "react-router";

import type { components } from "../api/schema";
import { Callout } from "../design-system";

type Model = Pick<components["schemas"]["ModelOut"], "provider_label" | "unavailable_code">;

/** Links to where the user adds the keys that lock some of the models. */
export function MissingKeysCallout({ models }: { models: Model[] }) {
  const providers = new Set(
    models
      .filter((model) => model.unavailable_code === "missing_key")
      .map((model) => model.provider_label),
  );
  if (providers.size === 0) return null;
  return (
    <Callout>
      To use the models of {[...providers].join(" or ")}, add your own API key in{" "}
      <MuiLink component={Link} to="/settings?tab=llm-account" color="inherit">
        Settings › LLM account
      </MuiLink>
      . If a key is already saved there, enter it again.
    </Callout>
  );
}
