import type { RunChoices, RunParams } from "./api";

/** "GPT-OSS 120B on Groq": two providers may offer one model. It may be off the list by now. */
export function describeRunModel({ provider, model }: RunParams, models: RunChoices["models"]) {
  const listed = models.find((item) => item.provider === provider && item.model === model);
  return `${listed?.label ?? model} on ${listed?.provider_label ?? provider}`;
}
