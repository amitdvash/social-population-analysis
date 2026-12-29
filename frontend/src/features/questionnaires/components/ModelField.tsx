import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";

import { Callout, SelectField } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount, formatMoment } from "../../../shared/format";
import { PRICES, withAvailability } from "../../../shared/llmModels";
import {
  describeLeftShort,
  describeQuota,
  describeUnknown,
  describeUsedUp,
  quotaOf,
  useLlmUsage,
  type LlmUsage,
  type LlmUsageLoad,
} from "../../../shared/llmUsage";
import { MissingKeysCallout } from "../../../shared/MissingKeysCallout";
import type { RunChoices } from "../api";
import { NOT_TESTED_RISK } from "../runModel";
import { AddModelDialog } from "./AddModelDialog";

type Model = RunChoices["models"][number];

// A model's name may contain any separator.
const modelKey = ({ provider, model }: Model) => JSON.stringify([provider, model]);

/** Whether the provider said that the account pays for a model whose price the account decides. */
const paysByAccount = ({ price }: Model, usage: LlmUsage | undefined) =>
  price === "free_up_to_daily_limit" ? (usage?.is_paid ?? null) : null;

function describePrice(model: Model, usage: LlmUsage | undefined): string {
  const { price, free_requests_per_day } = model;
  const quota = quotaOf(usage, model.model);
  if (price === "free" && free_requests_per_day !== null && !quota)
    return `free, about ${formatCount(free_requests_per_day)} requests a day`;
  const isPaid = paysByAccount(model, usage);
  const name = isPaid === null ? PRICES[price] : isPaid ? "paid" : "free";
  const left = quota && describeLeftShort(quota);
  return left ? `${name} · ${left}` : name;
}

function describeModel(model: Model, usage: LlmUsage | undefined): string {
  const name = model.sends_posts_out
    ? `${model.label} · ${model.provider_label} · ${describePrice(model, usage)}`
    : model.label;
  return withAvailability(model.is_added ? `${name} · not tested` : name, model);
}

/** What is left on the account for the chosen model, or that it is not known. */
function AmountLeft({ model, load }: { model: Model; load: LlmUsageLoad }) {
  const quota = load.state === "done" ? quotaOf(load.usage, model.model) : undefined;
  return (
    <Typography variant="bodyStrong" component="div">
      {quota ? `${describeQuota(quota)}.` : describeUnknown(model.provider_label, load)}
    </Typography>
  );
}

/** How a run that the used-up limit stopped can go on. */
function describeWayOn({ unit, resets_at }: LlmUsage["quotas"][number], label: string): string {
  if (unit === "usd") {
    const orWait = resets_at === null ? "" : " or wait until it is back";
    return `Raise the limit in your ${label} account${orWait}, and then resume the run.`;
  }
  return resets_at === null
    ? "You can resume it later."
    : "You can resume it when the limit is back.";
}

/** Says so when the run cannot finish today, by the real numbers or else the documented ones. */
function LimitWarning({ model, usage, run, alternatives }: LimitWarningProps) {
  const { free_requests_per_day, free_tokens_per_day } = model;
  const quota = quotaOf(usage, model.model);
  if (quota?.remaining === 0) {
    return (
      <Callout tone="warning">
        {describeUsedUp(quota, "this model", model.provider_label)} A run you start now{" "}
        {quota.read_at === null ? "will probably" : "may"} stop at once.{" "}
        {describeWayOn(quota, model.provider_label)}
        {alternatives.length > 0 && ` You can also choose ${alternatives.join(" or ")}.`}
      </Callout>
    );
  }
  if (!run) return null;
  const readAt = quota?.read_at ?? null;
  const requestsLeft = quota?.unit === "daily_requests" ? quota.remaining : null;
  if (requestsLeft !== null && run.requests > requestsLeft) {
    return (
      <Callout tone="warning">
        This run needs up to {formatCount(run.requests)} requests, one per author, and only{" "}
        {formatCount(requestsLeft)}{" "}
        {readAt === null ? "are left" : `were left as of ${formatMoment(readAt)}`}. When they are
        used up the run stops, and you can resume it later.
      </Callout>
    );
  }
  const isOverFreeDay =
    (requestsLeft === null &&
      free_requests_per_day !== null &&
      run.requests > free_requests_per_day) ||
    (free_tokens_per_day !== null && run.tokens > free_tokens_per_day);
  if (model.price === "paid" || paysByAccount(model, usage) || !isOverFreeDay) return null;
  return (
    <Callout tone="warning">
      On a free account this run will not finish in one day. It needs up to{" "}
      {formatCount(run.requests)} requests, one per author
      {free_tokens_per_day !== null && `, and about ${formatCount(run.tokens)} tokens`}. When the
      limit is used up the run stops, and you can resume it later.
    </Callout>
  );
}

/** What the model costs, by what the provider reports or else by what its documentation says. */
function describeCost(model: Model, usage: LlmUsage | undefined): string {
  const { provider_label: provider, free_requests_per_day, free_tokens_per_day } = model;
  const isKnown = quotaOf(usage, model.model) !== undefined;
  if (model.price === "paid") {
    return `This model is paid: ${provider} charges your own account there.`;
  }
  if (model.price === "free") {
    if (isKnown || free_requests_per_day === null) {
      return "This model is free, and a run makes one request per author.";
    }
    return `This model is free. ${provider} lets a free account make about ${formatCount(free_requests_per_day)} requests a day to its free models, and a run makes one per author.`;
  }
  const isPaid = paysByAccount(model, usage);
  if (isPaid)
    return `Your ${provider} account is on a paid plan: ${provider} charges it for this model.`;
  const plan =
    isPaid === false
      ? `Your ${provider} account is on the free plan.`
      : `Your ${provider} account decides whether this model is free or paid.`;
  if (free_requests_per_day === null || free_tokens_per_day === null) return plan;
  return isKnown
    ? `${plan} A free account also gets about ${formatCount(free_tokens_per_day)} tokens a day, and how many of them are left is unknown.`
    : `${plan} A free account gets about ${formatCount(free_requests_per_day)} requests and ${formatCount(free_tokens_per_day)} tokens a day.`;
}

type LimitWarningProps = {
  model: Model;
  /** Undefined while it is not known. */
  usage: LlmUsage | undefined;
  run: RunUsage | undefined;
  /** The same model where a run can start now, as the list describes it. */
  alternatives: string[];
};

function OutsideModelNotes({ load, ...props }: LimitWarningProps & { load: LlmUsageLoad }) {
  const { model, usage } = props;
  return (
    <>
      <Callout tone="warning">
        Author posts will be sent to an outside service, {model.provider_label}, for this run.
      </Callout>
      {model.is_added && (
        <Callout tone="warning">This model is not tested: {NOT_TESTED_RISK}</Callout>
      )}
      <Callout>
        {describeCost(model, usage)}
        <AmountLeft model={model} load={load} />
      </Callout>
      <LimitWarning {...props} />
    </>
  );
}

/** Roughly what the run asks of the model. */
export type RunUsage = { requests: number; tokens: number };

type ModelFieldProps = {
  models: Model[];
  model: Model | undefined;
  onChange: (model: Model | undefined) => void;
  /** Undefined until the form says what to score. */
  usage: RunUsage | undefined;
  /** Whether the user can add models of an outside provider. */
  canAddModels: boolean;
};

/** The run form's choice of LLM, with what the chosen one costs and where posts go. */
export function ModelField({ models, model, onChange, usage, canAddModels }: ModelFieldProps) {
  const [isAdding, setIsAdding] = useState(false);
  const loads = useLlmUsage(
    models
      .filter((item) => item.sends_posts_out && item.unavailable_code !== "missing_key")
      .map((item) => item.provider),
  );
  const loadOf = (item: Model) => loads.get(item.provider) ?? { state: "loading" as const };
  const usageOf = (item: Model) => {
    const load = loadOf(item);
    return load.state === "done" ? load.usage : undefined;
  };
  const describe = (item: Model) => describeModel(item, usageOf(item));
  return (
    <>
      <Box
        sx={{
          display: "flex",
          flexDirection: { xs: "column", sm: "row" },
          alignItems: { xs: "stretch", sm: "flex-start" },
          gap: tokens.space.sm,
        }}
      >
        <SelectField
          label="LLM"
          helperText={
            model && !model.sends_posts_out
              ? "Runs on our own server and is slow: it can take minutes per author."
              : undefined
          }
          value={model ? modelKey(model) : ""}
          placeholder={models.length > 0 ? "Choose a model" : "No model is set up"}
          onChange={(key) => onChange(models.find((item) => modelKey(item) === key))}
          options={models.map((item) => ({
            value: modelKey(item),
            label: describe(item),
            disabled: item.unavailable_code !== null,
          }))}
        />
        {canAddModels && (
          <Button
            variant="outlined"
            // Beside the field and not its label, which is this high.
            sx={{ flexShrink: 0, mt: { sm: tokens.space.lg } }}
            onClick={() => setIsAdding(true)}
          >
            Add a model
          </Button>
        )}
      </Box>
      {isAdding && <AddModelDialog models={models} onClose={() => setIsAdding(false)} />}
      {model?.unavailable_code === "not_ready" && (
        <Callout tone="warning">
          {model.unavailable_reason} This page checks again every few seconds.
        </Callout>
      )}
      <MissingKeysCallout models={models} />
      {model &&
        (model.sends_posts_out ? (
          <OutsideModelNotes
            model={model}
            load={loadOf(model)}
            usage={usageOf(model)}
            run={usage}
            alternatives={models
              .filter(
                (item) =>
                  item.model_id === model.model_id &&
                  item.provider !== model.provider &&
                  item.unavailable_code === null &&
                  quotaOf(usageOf(item), item.model)?.remaining !== 0,
              )
              .map(describe)}
          />
        ) : (
          <Callout>Author posts are not sent to any outside service for this run.</Callout>
        ))}
    </>
  );
}
