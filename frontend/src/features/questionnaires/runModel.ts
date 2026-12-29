import type { RunChoices, RunParams } from "./api";

/** What may go wrong with a model that is not one of the recommended ones. */
export const NOT_TESTED_RISK =
  "it may not return the format a run needs, so a run can fail or leave authors without scores, and the quality of its scores is unknown. Try it on a small sample first.";

/**
 * "GPT-OSS 120B on Groq": two providers may offer one model. It may be off the list by now, or on
 * another user's list only, so a run keeps its name; runs from before that take it from the list.
 * `answeredBy` names the providers a finished run asked, since a resume may change the provider.
 */
export function describeRunModel(
  { provider, model, model_label }: RunParams,
  models: RunChoices["models"],
  answeredBy: string[] = [],
) {
  const listed = models.find((item) => item.provider === provider && item.model === model);
  const providerLabel = models.find((item) => item.provider === provider)?.provider_label;
  const providers = answeredBy.length > 0 ? answeredBy : [providerLabel ?? provider];
  return `${model_label ?? listed?.label ?? model} on ${providers.join(" and ")}`;
}
