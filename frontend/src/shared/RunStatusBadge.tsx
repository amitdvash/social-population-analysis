import { StatusBadge, type Status } from "../design-system";
import type { RunStatus } from "./runs";

/**
 * The badge for a run: an interrupted run has the failed style with its own label, and a
 * cancelled or stopped one the neutral queued style, since the kit has no such states.
 */
function badgeFor(status: RunStatus): { status: Status; label?: string } {
  if (status === "succeeded") return { status: "done" };
  if (status === "interrupted") return { status: "failed", label: "Interrupted" };
  if (status === "cancelled") return { status: "queued", label: "Cancelled" };
  if (status === "stopped") return { status: "queued", label: "Stopped" };
  return { status };
}

export function RunStatusBadge({ status }: { status: RunStatus }) {
  return <StatusBadge {...badgeFor(status)} />;
}
