import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Callout, FormDialog, TextInputField } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { messageOf } from "../../../shared/apiErrors";
import { formatCount, formatUnitPrice } from "../../../shared/format";
import { PRICES } from "../../../shared/llmModels";
import { llmUsageKey } from "../../../shared/llmUsage";
import { Loaded } from "../../../shared/Loaded";
import { MissingKeysCallout } from "../../../shared/MissingKeysCallout";
import { useLoad } from "../../../shared/useLoad";
import {
  addModel,
  listAddableModels,
  RUN_CHOICES_KEY,
  removeModel,
  type ModelList,
  type RunChoices,
} from "../api";
import { NOT_TESTED_RISK } from "../runModel";

// More than anyone reads; the search finds the rest.
const MAX_SHOWN = 30;

type Offered = RunChoices["models"][number];
type Listed = ModelList["models"][number];

type Row = Pick<Offered, "provider" | "provider_label" | "model" | "label" | "price"> & {
  status: "added" | "recommended" | "new";
  /** Undefined when the provider's list does not have the model, or could not be read. */
  listed?: Listed;
  /** Whether the provider's list was read, and the model is not in it. */
  isGone?: boolean;
};

const rowKey = ({ provider, model }: Pick<Row, "provider" | "model">) =>
  JSON.stringify([provider, model]);

/** The user's own models, then the recommended ones, then the rest as the providers list them. */
function toRows(lists: ModelList[], offered: Offered[]): Row[] {
  const listed = lists.flatMap(({ provider, provider_label, models }) =>
    models.map((item) => ({ ...item, provider, provider_label, listed: item })),
  );
  const byKey = new Map(listed.map((row) => [rowKey(row), row]));
  const outside = offered.filter((item) => item.sends_posts_out);
  const own = outside
    .map((item): Row => {
      const match = byKey.get(rowKey(item))?.listed;
      const list = lists.find(({ provider }) => provider === item.provider);
      return {
        ...item,
        status: item.is_added ? "added" : "recommended",
        listed: match,
        isGone: !match && list?.unavailable_code === null,
      };
    })
    .sort((a, b) => a.status.localeCompare(b.status));
  const ownKeys = new Set(own.map(rowKey));
  return [
    ...own,
    ...listed
      .filter((row) => !ownKeys.has(rowKey(row)))
      .map((row): Row => ({ ...row, status: "new" })),
  ];
}

/** Whether the row has every word of the search, in its names, provider or price. */
function matches(row: Row, search: string): boolean {
  const text = [row.label, row.model, row.provider_label, PRICES[row.price]].join(" ");
  const words = search.toLowerCase().split(/\s+/);
  return words.every((word) => text.toLowerCase().includes(word));
}

function describePrice({ price, listed }: Row): string {
  if (price !== "paid" || !listed || listed.input_price === null || listed.output_price === null) {
    return PRICES[price];
  }
  const { input_price, output_price } = listed;
  return `paid, from ${formatUnitPrice(input_price)} in and ${formatUnitPrice(output_price)} out per million tokens`;
}

function ModelRow({ row, children }: { row: Row; children: React.ReactNode }) {
  const details = [
    row.provider_label,
    describePrice(row),
    ...(row.listed ? [`context of ${formatCount(row.listed.context_tokens)} tokens`] : []),
  ];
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
          {row.label}{" "}
          <Typography variant="small" component="span" sx={{ color: "text.secondary" }}>
            · {row.status === "recommended" ? "Recommended" : "Not tested"}
          </Typography>
        </Typography>
        <Typography variant="small" sx={{ color: "text.secondary" }}>
          {details.join(" · ")}
        </Typography>
        {row.isGone && (
          <Typography variant="small" sx={{ color: "warning.main" }}>
            {row.provider_label} does not offer this model now, or not in a form a run can use.
          </Typography>
        )}
      </Box>
      {children}
    </Box>
  );
}

type AddModelDialogProps = {
  /** What the run form offers now, with the models the user added. */
  models: Offered[];
  onClose: () => void;
};

function ModelSearch({ lists, models }: { lists: ModelList[]; models: Offered[] }) {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [changing, setChanging] = useState<string>();
  const [error, setError] = useState("");
  const policies = lists.flatMap(({ posts_policy }) => posts_policy ?? []);
  const found = toRows(lists, models).filter((row) => matches(row, search.trim()));

  async function change(row: Row, save: typeof addModel) {
    setError("");
    setChanging(rowKey(row));
    try {
      await save({ provider: row.provider, model: row.model });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: RUN_CHOICES_KEY }),
        queryClient.invalidateQueries({ queryKey: llmUsageKey(row.provider) }),
      ]);
    } catch (caught) {
      setError(messageOf(caught, "Your list didn't change. Check your connection and try again."));
    } finally {
      setChanging(undefined);
    }
  }

  return (
    <>
      <TextInputField
        label="Search models"
        placeholder="A name, a provider or a price, e.g. free"
        value={search}
        onChange={setSearch}
      />
      {policies.length > 0 && <Callout>{policies.join(" ")}</Callout>}
      <MissingKeysCallout models={lists} />
      {lists
        .filter((list) => list.unavailable_code === "not_ready")
        .map((list) => (
          <Callout key={list.provider} tone="warning">
            {list.unavailable_reason}
          </Callout>
        ))}
      {error && <Callout tone="warning">{error}</Callout>}
      {/* The list scrolls alone, so the search and the Close button stay in view. */}
      <Box
        component="ul"
        aria-label="Models"
        sx={{ m: 0, p: 0, listStyle: "none", overflowY: "auto", flex: "1 1 auto", minHeight: 160 }}
      >
        {found.slice(0, MAX_SHOWN).map((row) => (
          <ModelRow key={rowKey(row)} row={row}>
            {row.status !== "recommended" && (
              <Button
                variant="outlined"
                sx={{ flexShrink: 0 }}
                aria-label={`${row.status === "added" ? "Remove" : "Add"} ${row.label} (${row.provider_label})`}
                loading={changing === rowKey(row)}
                disabled={changing !== undefined}
                onClick={() => void change(row, row.status === "added" ? removeModel : addModel)}
              >
                {row.status === "added" ? "Remove" : "Add"}
              </Button>
            )}
          </ModelRow>
        ))}
      </Box>
      <Typography variant="small" role="status" sx={{ color: "text.secondary" }}>
        {found.length > MAX_SHOWN
          ? `Showing ${MAX_SHOWN} of ${formatCount(found.length)} models. Search to find the others.`
          : found.length === 0
            ? "No model matches. Try another word."
            : `${formatCount(found.length)} ${found.length === 1 ? "model" : "models"}`}
      </Typography>
    </>
  );
}

/** Adds models of the allowed providers to the user's own list, and removes them from it. */
export function AddModelDialog({ models, onClose }: AddModelDialogProps) {
  const { load, retry } = useLoad(["addableModels"], listAddableModels);
  return (
    <FormDialog
      open
      title="Add a model"
      description="These are models that the providers offer now. The ones you add are only on your own list."
      cancelLabel="Close"
      onCancel={onClose}
    >
      <Callout tone="warning">
        &quot;Not tested&quot; means that we have not tried the model: {NOT_TESTED_RISK}
      </Callout>
      <Loaded
        load={load}
        onRetry={retry}
        errorMessage="The models didn't load."
        loadingVariant="spinner"
      >
        {(lists) => <ModelSearch lists={lists} models={models} />}
      </Loaded>
    </FormDialog>
  );
}
