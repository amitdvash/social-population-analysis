import { formatCount } from "../../shared/format";
import type { RunChoices, RunParams, RunSummary } from "./api";

type Model = RunChoices["models"][number];
export type ReasoningLevel = NonNullable<Model["reasoning_levels"]>[number]["level"];
export type TextSize = Model["text_sizes"][number];

export const REASONING_LABELS: Record<ReasoningLevel, string> = {
  low: "Low",
  medium: "Medium",
  high: "High",
};
export const TEXT_LABELS: Record<TextSize, string> = { standard: "Standard", long: "Long" };

/** The API limits the text in bytes: a letter takes one in English and two in Hebrew. */
export const describeCharacters = (bytes: number) =>
  `${formatCount(bytes)} English or ${formatCount(bytes / 2)} Hebrew characters`;

/**
 * What a run on the model uses: the researcher's choice, or the default where the model does not
 * offer it. Without a level, the model reasons by its own default.
 */
export function settingsFor(
  { reasoning_levels, text_sizes }: Model,
  chosenLevel: ReasoningLevel | undefined,
  chosenText: TextSize,
) {
  const offered = (level: ReasoningLevel | undefined) =>
    reasoning_levels?.find((item) => item.level === level);
  return {
    reasoning: offered(chosenLevel) ?? offered("low"),
    text: text_sizes.includes(chosenText) ? chosenText : ("standard" as const),
  };
}

/** A run's two settings in words, also for a run from before they could be chosen. */
export function describeRunSettings(
  { reasoning, text_per_author }: RunParams,
  { max_posts_bytes: bytes }: RunSummary["provenance"],
): string {
  const level = reasoning
    ? REASONING_LABELS[reasoning]
    : "the model's default, or Low where the model takes it";
  const text = TEXT_LABELS[text_per_author ?? "standard"];
  const upTo = typeof bytes === "number" ? `, up to about ${describeCharacters(bytes)}` : "";
  return `Reasoning: ${level}. Text per author: ${text}${upTo}.`;
}
