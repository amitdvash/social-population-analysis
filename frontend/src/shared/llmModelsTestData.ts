import type { ProviderModel, ProviderModels } from "./llmModels";

/** A paid model that nobody turned on; `overrides` changes single fields. */
export const aProviderModel = (overrides: Partial<ProviderModel> = {}): ProviderModel => ({
  model: "maker/quartz-30b:v1",
  label: "Maker: Quartz 30B",
  price: "paid",
  is_tested: false,
  is_default: false,
  is_on: false,
  input_price: 2,
  output_price: 10,
  context_tokens: 131072,
  ...overrides,
});

export const readModels = (...models: ProviderModel[]): ProviderModels => ({
  models,
  unavailable_code: null,
  unavailable_reason: null,
});
