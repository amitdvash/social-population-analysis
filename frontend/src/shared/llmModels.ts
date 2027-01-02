import { api, unwrap } from "../api/client";
import type { components } from "../api/schema";
import { formatUnitPrice } from "./format";
import { useLoad } from "./useLoad";

type Offered = Pick<components["schemas"]["ModelOut"], "price" | "unavailable_code">;

/** A provider's models: those the user can choose for a run, and those they may turn on. */
export type ProviderModels = components["schemas"]["LlmModelListOut"];
export type ProviderModel = ProviderModels["models"][number];

/** What may go wrong with a model that nobody here ran a questionnaire on. */
export const NOT_TESTED_RISK =
  "it may not return the format a run needs, so a run can fail or leave authors without scores, and the quality of its scores is unknown. Try it on a small sample first.";

/** What using a model costs, in words. */
export const PRICES: Record<Offered["price"], string> = {
  free: "free",
  paid: "paid",
  free_up_to_daily_limit: "free up to a daily limit, or paid",
};

/** Adds to an option's name why it can't be chosen, if it can't. */
export function withAvailability(name: string, { unavailable_code }: Offered): string {
  if (unavailable_code === "missing_key") return `${name} · needs your API key`;
  if (unavailable_code === "not_ready") return `${name} · not ready`;
  return name;
}

export const providerModelsKey = (provider: string) => ["llmModels", provider];

/** Asks the provider itself, so it may be slow or fail: nothing else should wait for it. */
export function useProviderModels(provider: string) {
  return useLoad<ProviderModels>(providerModelsKey(provider), () =>
    unwrap(api.GET("/api/llm-models/{provider}", { params: { path: { provider } } })),
  );
}

/** "$2.00 in and $10.00 out per million tokens", or undefined when the provider does not say. */
export function describeTokenPrice({
  input_price,
  output_price,
}: Pick<ProviderModel, "input_price" | "output_price">): string | undefined {
  if (input_price === null || output_price === null) return undefined;
  return `${formatUnitPrice(input_price)} in and ${formatUnitPrice(output_price)} out per million tokens`;
}
