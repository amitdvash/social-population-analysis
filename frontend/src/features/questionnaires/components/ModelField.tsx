import MuiLink from "@mui/material/Link";
import { Link } from "react-router";

import { Callout, SelectField } from "../../../design-system";
import { formatCount } from "../../../shared/format";
import type { RunChoices } from "../api";

type Model = RunChoices["models"][number];

const PRICES: Record<Model["price"], string> = {
  free: "free",
  paid: "paid",
  free_up_to_daily_limit: "free up to a daily limit, or paid",
};

// A model's name may contain any separator.
const modelKey = ({ provider, model }: Model) => JSON.stringify([provider, model]);

function describePrice({ price, free_requests_per_day }: Model): string {
  return price === "free" && free_requests_per_day !== null
    ? `free, about ${formatCount(free_requests_per_day)} requests a day`
    : PRICES[price];
}

function describeModel(model: Model): string {
  const name = model.sends_posts_out
    ? `${model.label} · ${model.provider_label} · ${describePrice(model)}`
    : model.label;
  if (model.unavailable_code === "missing_key") return `${name} · needs your API key`;
  if (model.unavailable_code === "not_ready") return `${name} · not ready`;
  return name;
}

/** Links to where the user adds the keys that lock some of the models. */
function MissingKeys({ models }: { models: Model[] }) {
  const providers = new Set(
    models
      .filter((model) => model.unavailable_code === "missing_key")
      .map((model) => model.provider_label),
  );
  if (providers.size === 0) return null;
  return (
    <Callout>
      To use the models of {[...providers].join(" or ")}, add your own API key in{" "}
      <MuiLink component={Link} to="/settings?tab=llm-account" color="inherit">
        Settings › LLM account
      </MuiLink>
      .
    </Callout>
  );
}

function OutsideModelNotes({ model, usage }: { model: Model; usage: RunUsage | undefined }) {
  const { provider_label: provider, free_requests_per_day, free_tokens_per_day } = model;
  const isOverFreeDay =
    usage !== undefined &&
    ((free_requests_per_day !== null && usage.requests > free_requests_per_day) ||
      (free_tokens_per_day !== null && usage.tokens > free_tokens_per_day));
  return (
    <>
      <Callout tone="warning">
        Author posts will be sent to an outside service, {provider}, for this run.
      </Callout>
      {model.price === "paid" && (
        <Callout>This model is paid: {provider} charges your own account there.</Callout>
      )}
      {model.price === "free_up_to_daily_limit" && (
        <Callout>
          Your {provider} account decides whether this model is free or paid.
          {free_requests_per_day !== null &&
            free_tokens_per_day !== null &&
            ` A free account gets about ${formatCount(free_requests_per_day)} requests and ${formatCount(free_tokens_per_day)} tokens a day.`}
        </Callout>
      )}
      {model.price === "free" && free_requests_per_day !== null && (
        <Callout>
          This model is free. {provider} lets a free account make about{" "}
          {formatCount(free_requests_per_day)} requests a day to its free models, and a run makes
          one per author.
        </Callout>
      )}
      {model.price !== "paid" && isOverFreeDay && (
        <Callout tone="warning">
          On a free account this run will not finish in one day. It needs up to{" "}
          {formatCount(usage.requests)} requests, one per author
          {free_tokens_per_day !== null && `, and about ${formatCount(usage.tokens)} tokens`}. When
          the limit is used up the run stops, and you can resume it later.
        </Callout>
      )}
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
};

/** The run form's choice of LLM, with what the chosen one costs and where posts go. */
export function ModelField({ models, model, onChange, usage }: ModelFieldProps) {
  return (
    <>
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
          label: describeModel(item),
          disabled: item.unavailable_code !== null,
        }))}
      />
      {model?.unavailable_code === "not_ready" && (
        <Callout tone="warning">
          {model.unavailable_reason} This page checks again every few seconds.
        </Callout>
      )}
      <MissingKeys models={models} />
      {model &&
        (model.sends_posts_out ? (
          <OutsideModelNotes model={model} usage={usage} />
        ) : (
          <Callout>Author posts are not sent to any outside service for this run.</Callout>
        ))}
    </>
  );
}
