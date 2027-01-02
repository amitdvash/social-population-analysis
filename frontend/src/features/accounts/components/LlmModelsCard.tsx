import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";

import { Callout, SectionCard, TextInputField } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { messageOf } from "../../../shared/apiErrors";
import { formatCount } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import {
  describeTokenPrice,
  NOT_TESTED_RISK,
  PRICES,
  providerModelsKey,
  useProviderModels,
  type ProviderModel,
  type ProviderModels,
} from "../../../shared/llmModels";
import { llmUsageKey } from "../../../shared/llmUsage";
import { turnOffModel, turnOnModel } from "../api";

// More than anyone reads; the search finds the rest.
const MAX_SHOWN = 10;

/** Whether the model has every word of the search, in its names or price. */
function matches(model: ProviderModel, search: string): boolean {
  const text = [model.label, model.model, PRICES[model.price]].join(" ").toLowerCase();
  return search
    .toLowerCase()
    .split(/\s+/)
    .every((word) => text.includes(word));
}

function describeDetails(model: ProviderModel): string {
  const price = model.price === "free" ? undefined : describeTokenPrice(model);
  return [
    price ? `${PRICES[model.price]}, ${price}` : PRICES[model.price],
    ...(model.context_tokens === null
      ? []
      : [`context of ${formatCount(model.context_tokens)} tokens`]),
  ].join(" · ");
}

type ModelRowProps = { model: ProviderModel; isGone: boolean; children?: React.ReactNode };

function ModelRow({ model, isGone, children }: ModelRowProps) {
  return (
    <Box
      component="li"
      sx={{
        display: "flex",
        alignItems: "center",
        gap: tokens.space.md,
        py: tokens.space.sm,
        borderBottom: `1px solid ${tokens.color.surfaceSecondary}`,
      }}
    >
      <Box sx={{ flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>
        <Typography variant="bodyStrong" component="div">
          {model.label}
          {!model.is_tested && (
            <Typography variant="small" component="span" sx={{ color: "text.secondary" }}>
              {" "}
              · Not tested
            </Typography>
          )}
        </Typography>
        <Typography variant="small" sx={{ color: "text.secondary" }}>
          {describeDetails(model)}
        </Typography>
        {isGone && (
          <Typography variant="small" sx={{ color: "warning.main" }}>
            The provider does not offer it now, or not in a form a run can use.
          </Typography>
        )}
      </Box>
      {children}
    </Box>
  );
}

type ModelGroupProps = {
  title: string;
  /** Between the title and the models. */
  children?: React.ReactNode;
  models: React.ReactNode[];
  /** Under the models, e.g. that there are none. */
  note?: string;
};

function ModelGroup({ title, children, models, note }: ModelGroupProps) {
  const titleId = useId();
  return (
    <Box
      component="section"
      aria-labelledby={titleId}
      sx={{ display: "flex", flexDirection: "column", gap: tokens.space.sm }}
    >
      <Typography id={titleId} variant="label" component="h3">
        {title}
      </Typography>
      {children}
      {models.length > 0 && (
        <Box component="ul" sx={{ m: 0, p: 0, listStyle: "none" }}>
          {models}
        </Box>
      )}
      {note && (
        <Typography variant="small" role="status" sx={{ color: "text.secondary" }}>
          {note}
        </Typography>
      )}
    </Box>
  );
}

function describeFound(count: number): string {
  if (count === 0) return "No model matches. Try another word.";
  return count > MAX_SHOWN
    ? `Showing ${MAX_SHOWN} of ${formatCount(count)} models. Search to find the others.`
    : `${formatCount(count)} ${count === 1 ? "model" : "models"}`;
}

type ModelGroupsProps = { provider: string; isLocal: boolean; list: ProviderModels };

function ModelGroups({ provider, isLocal, list }: ModelGroupsProps) {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [changing, setChanging] = useState<string>();
  const [error, setError] = useState("");
  const isRead = list.unavailable_code === null;
  const found = list.models.filter(
    (item) => !item.is_default && !item.is_on && matches(item, search.trim()),
  );

  async function change(model: string, save: typeof turnOnModel) {
    setError("");
    setChanging(model);
    try {
      await save({ provider, model });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: providerModelsKey(provider) }),
        queryClient.invalidateQueries({ queryKey: llmUsageKey(provider) }),
      ]);
    } catch (caught) {
      setError(messageOf(caught, "Nothing changed. Check your connection and try again."));
    } finally {
      setChanging(undefined);
    }
  }

  const rowsOf = (models: ProviderModel[]) =>
    models.map((model) => (
      <ModelRow
        key={model.model}
        model={model}
        isGone={
          // Only an outside provider has a list that a model can leave.
          !isLocal && isRead && (model.is_default || model.is_on) && model.context_tokens === null
        }
      >
        <Button
          variant="outlined"
          sx={{ flexShrink: 0 }}
          aria-label={`${model.is_on ? "Turn off" : "Turn on"} ${model.label}`}
          loading={changing === model.model}
          disabled={changing !== undefined}
          onClick={() => void change(model.model, model.is_on ? turnOffModel : turnOnModel)}
        >
          {model.is_on ? "Turn off" : "Turn on"}
        </Button>
      </ModelRow>
    ));
  const defaults = list.models.filter((item) => item.is_default && item.is_on);
  const turnedOff = list.models.filter((item) => item.is_default && !item.is_on);
  const own = list.models.filter((item) => !item.is_default && item.is_on);

  return (
    <>
      {!isLocal && (
        <Callout>
          &quot;Not tested&quot; means that we have not tried the model: {NOT_TESTED_RISK}
        </Callout>
      )}
      {error && <Callout tone="warning">{error}</Callout>}
      <ModelGroup
        title="On from the start"
        models={rowsOf(defaults)}
        note={defaults.length === 0 ? "You turned all of them off." : undefined}
      />
      {turnedOff.length > 0 && <ModelGroup title="Turned off by you" models={rowsOf(turnedOff)} />}
      {!isLocal && (
        <>
          <ModelGroup
            title="Turned on by you"
            models={rowsOf(own)}
            note={own.length === 0 ? "None yet. Turn one on below." : undefined}
          />
          <ModelGroup
            title="More models"
            models={rowsOf(found.slice(0, MAX_SHOWN))}
            note={isRead ? describeFound(found.length) : undefined}
          >
            {isRead ? (
              <TextInputField
                label="Search models"
                placeholder="A name or a price, e.g. free"
                value={search}
                onChange={setSearch}
              />
            ) : (
              <Callout tone="warning">{list.unavailable_reason}</Callout>
            )}
          </ModelGroup>
        </>
      )}
    </>
  );
}

type LlmModelsCardProps = {
  provider: string;
  title: string;
  /** Whether the models run on the installation's own server. */
  isLocal?: boolean;
};

/** Which of a provider's models the user can choose for a run, and turning them on and off. */
export function LlmModelsCard({ provider, title, isLocal = false }: LlmModelsCardProps) {
  const { load, retry } = useProviderModels(provider);
  return (
    <SectionCard
      title={title}
      description="The models you can choose for a run. What you turn on or off changes only your own list, and runs that already started keep their model."
    >
      <Loaded
        load={load}
        onRetry={retry}
        errorMessage="The models didn't load."
        loadingVariant="spinner"
      >
        {(list) => <ModelGroups provider={provider} isLocal={isLocal} list={list} />}
      </Loaded>
    </SectionCard>
  );
}
