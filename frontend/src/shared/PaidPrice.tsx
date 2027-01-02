import type { components } from "../api/schema";
import { describeTokenPrice, useProviderModels } from "./llmModels";

type PaidPriceProps = {
  model: Pick<components["schemas"]["ModelOut"], "provider" | "provider_label" | "model">;
};

/** Who pays for a paid model, and its price as the provider lists it now. */
export function PaidPrice({ model: { provider, provider_label, model } }: PaidPriceProps) {
  const { load } = useProviderModels(provider);
  const listed =
    load.state === "done" ? load.data.models.find((item) => item.model === model) : undefined;
  const price = listed && describeTokenPrice(listed);
  return (
    <>
      This model is paid: {provider_label} charges your own account there.{" "}
      {load.state === "loading"
        ? "Reading its price…"
        : price
          ? `Its listed price is ${price}.`
          : "Its price could not be read now."}
    </>
  );
}
