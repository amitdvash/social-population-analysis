import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

import { HoverDetails, KeyValueList } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount, formatUnitPrice } from "../../../shared/format";
import { NOT_TESTED_RISK, PRICES, type ProviderModel } from "../../../shared/llmModels";

const SHORT_PRICES: Record<ProviderModel["price"], string> = {
  free: "Free",
  paid: "Paid",
  free_up_to_daily_limit: "Free daily limit",
};

function describeShortPrice({ price, input_price, output_price }: ProviderModel): string {
  if (price === "free" || input_price === null || output_price === null) return SHORT_PRICES[price];
  return `${formatUnitPrice(input_price)} / ${formatUnitPrice(output_price)}`;
}

function ModelDetails({ model, isGone }: { model: ProviderModel; isGone: boolean }) {
  const { price, input_price, output_price, context_tokens } = model;
  const hasTokenPrice = price !== "free" && input_price !== null && output_price !== null;
  const cost = PRICES[price].charAt(0).toUpperCase() + PRICES[price].slice(1);
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: tokens.space.sm }}>
      <Typography variant="bodyStrong">{model.label}</Typography>
      <KeyValueList
        items={[
          ...(price === "paid" && hasTokenPrice ? [] : [{ label: "Cost", value: cost }]),
          ...(hasTokenPrice
            ? [
                { label: "Input", value: `${formatUnitPrice(input_price)} per million tokens` },
                { label: "Output", value: `${formatUnitPrice(output_price)} per million tokens` },
              ]
            : []),
          ...(context_tokens === null
            ? []
            : [{ label: "Context", value: `${formatCount(context_tokens)} tokens` }]),
        ]}
      />
      {isGone && (
        <Typography variant="small" sx={{ color: "warning.main" }}>
          The provider does not offer it now, or not in a form a run can use.
        </Typography>
      )}
      {!model.is_tested && (
        <Typography variant="small" sx={{ color: "text.secondary" }}>
          Not tested: {NOT_TESTED_RISK}
        </Typography>
      )}
    </Box>
  );
}

type ModelRowProps = {
  model: ProviderModel;
  /** Whether the provider's list no longer has it. */
  isGone: boolean;
  /** The button at the end of the row. */
  children: React.ReactNode;
};

/** A model's name and price; pointing at it, focusing it or tapping it shows the rest. */
export function ModelRow({ model, isGone, children }: ModelRowProps) {
  return (
    <Box
      component="li"
      sx={{
        display: "flex",
        alignItems: "center",
        gap: tokens.space.md,
        py: tokens.space.xs,
        borderBottom: `1px solid ${tokens.color.surfaceSecondary}`,
      }}
    >
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <HoverDetails placement="left" details={<ModelDetails model={model} isGone={isGone} />}>
          <Box
            component="span"
            sx={{
              display: "flex",
              // On a phone the price goes under the name, in every row alike.
              flexDirection: { xs: "column", md: "row" },
              alignItems: { md: "baseline" },
              justifyContent: "space-between",
              columnGap: tokens.space.md,
            }}
          >
            <Typography variant="bodyStrong" component="span" sx={{ overflowWrap: "anywhere" }}>
              {model.label}
            </Typography>
            <Typography
              variant="small"
              component="span"
              sx={{ color: isGone ? "warning.main" : "text.secondary", flexShrink: 0 }}
            >
              {isGone ? "Not available now" : describeShortPrice(model)}
            </Typography>
          </Box>
        </HoverDetails>
      </Box>
      {children}
    </Box>
  );
}
