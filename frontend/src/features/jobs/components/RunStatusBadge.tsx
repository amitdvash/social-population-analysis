import { StatusBadge } from "../../../design-system";
import type { Run } from "../api";
import { badgeFor } from "../run";

export function RunStatusBadge({ status }: { status: Run["status"] }) {
  return <StatusBadge {...badgeFor(status)} />;
}
