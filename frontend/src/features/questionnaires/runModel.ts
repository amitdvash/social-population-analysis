import type { RunChoices, RunParams } from "./api";

/**
 * "GPT-OSS 120B on Groq": two providers may offer one model. It may be off the list by now.
 * `answeredBy` names the providers a finished run asked, since a resume may change the provider.
 */
export function describeRunModel(
  { provider, model }: RunParams,
  models: RunChoices["models"],
  answeredBy: string[] = [],
) {
  const listed = models.find((item) => item.provider === provider && item.model === model);
  const providers = answeredBy.length > 0 ? answeredBy : [listed?.provider_label ?? provider];
  return `${listed?.label ?? model} on ${providers.join(" and ")}`;
}
