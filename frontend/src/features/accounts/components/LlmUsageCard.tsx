import { Callout, KeyValueList, LoadingState, SectionCard } from "../../../design-system";
import {
  describeQuota,
  describeUnknown,
  describeUsedUp,
  useLlmUsage,
} from "../../../shared/llmUsage";
import type { LlmKey } from "../api";

// One limit may cover every paid model of the provider.
const MAX_NAMES = 3;

/** What is left on the user's account at a provider they saved a key for. */
export function LlmUsageCard({ llmKey: { provider, label } }: { llmKey: LlmKey }) {
  const load = useLlmUsage([provider]).get(provider) ?? { state: "loading" as const };

  if (load.state === "loading") {
    return (
      <SectionCard title={`Left on your ${label} account`}>
        <LoadingState variant="spinner" />
      </SectionCard>
    );
  }
  if (load.state === "failed") {
    return (
      <SectionCard title={`Left on your ${label} account`}>
        <Callout tone="warning">{describeUnknown(label, load)}</Callout>
      </SectionCard>
    );
  }
  const { models, quotas, is_paid } = load.usage;
  const covered = new Set(quotas.flatMap((quota) => quota.models));
  const namesOf = (names: string[]) => {
    const labels = models.filter(({ model }) => names.includes(model)).map((item) => item.label);
    return labels.length > MAX_NAMES
      ? `${labels[0]} and ${labels.length - 1} more`
      : labels.join(", ");
  };
  const unknown = models.map(({ model }) => model).filter((model) => !covered.has(model));
  return (
    <SectionCard title={`Left on your ${label} account`}>
      {quotas
        .filter((quota) => quota.remaining === 0)
        .map((quota) => (
          <Callout key={quota.models.join()} tone="warning">
            {describeUsedUp(quota, namesOf(quota.models), label)}
          </Callout>
        ))}
      <KeyValueList
        items={[
          { label: "Account", value: is_paid === null ? "Unknown" : is_paid ? "Paid" : "Free" },
          ...quotas.map((quota) => ({
            label: namesOf(quota.models),
            value: describeQuota(quota),
          })),
          ...(unknown.length > 0
            ? [{ label: namesOf(unknown), value: describeUnknown(label, load) }]
            : []),
        ]}
      />
    </SectionCard>
  );
}
