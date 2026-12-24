import { Callout } from "../design-system";

/** Says why a new run of a feature cannot start, next to its disabled start button. */
export function NotReadyCallout({ reason }: { reason: string }) {
  return <Callout tone="warning">New runs can't start yet. {reason}</Callout>;
}
