import { useQueries } from "@tanstack/react-query";

import { api, ApiError, unwrap } from "../api/client";
import type { components } from "../api/schema";
import { formatCount, formatMoment, formatUsd } from "./format";

/** What a provider reports about the user's own account there. */
export type LlmUsage = components["schemas"]["LlmUsageOut"];
type Quota = LlmUsage["quotas"][number];

export type LlmUsageLoad =
  | { state: "loading" }
  | { state: "failed"; isKeyRejected: boolean }
  | { state: "done"; usage: LlmUsage };

// Other pages and runs use up the same limit while a form is open.
const REFRESH_MS = 60_000;

export const llmUsageKey = (provider: string) => ["llmUsage", provider];

/**
 * What is left at each provider, which must have a saved key. Each one loads by itself, so a
 * slow provider holds back no other. Not `useLoad`: a number whose refresh failed is no longer
 * true, so it must not stay on screen.
 */
export function useLlmUsage(providers: string[]): Map<string, LlmUsageLoad> {
  const names = [...new Set(providers)];
  const queries = useQueries({
    queries: names.map((provider) => ({
      queryKey: llmUsageKey(provider),
      queryFn: () =>
        unwrap(api.GET("/api/llm-keys/{provider}/usage", { params: { path: { provider } } })),
      retry: false,
      refetchInterval: REFRESH_MS,
    })),
  });
  return new Map(names.map((provider, index) => [provider, toUsageLoad(queries[index])]));
}

function toUsageLoad(query: {
  status: "pending" | "error" | "success";
  data: LlmUsage | undefined;
  error: Error | null;
}): LlmUsageLoad {
  if (query.status === "error") {
    const { error } = query;
    return {
      state: "failed",
      isKeyRejected: error instanceof ApiError && error.code === "llm_key_rejected",
    };
  }
  return query.data === undefined ? { state: "loading" } : { state: "done", usage: query.data };
}

/** The limit that covers the model, or undefined when what is left is not known. */
export const quotaOf = (usage: LlmUsage | undefined, model: string): Quota | undefined =>
  usage?.quotas.find((quota) => quota.models.includes(model));

const formatAmount = ({ unit }: Quota, amount: number) =>
  unit === "usd" ? formatUsd(amount) : formatCount(amount);

/** When the number is from: an earlier reply's time, or this day. */
function leftWhen({ unit, read_at }: Quota): string {
  if (read_at !== null) return ` as of ${formatMoment(read_at)}`;
  return unit === "daily_requests" ? " today" : "";
}

/** For a list, e.g. "37 of 50 left today"; null when no limit is set. */
export function describeLeftShort(quota: Quota): string | null {
  const { limit, remaining } = quota;
  if (limit === null || remaining === null) return null;
  const left =
    remaining === 0
      ? "none left"
      : `${formatAmount(quota, remaining)} of ${formatAmount(quota, limit)} left`;
  return left + leftWhen(quota);
}

/** In full, e.g. "37 of 50 requests left today, back to 50 by tomorrow 02:00". */
export function describeQuota(quota: Quota): string {
  const { limit, remaining, resets_at, unit } = quota;
  if (limit === null || remaining === null) {
    return "No spending limit is set, and how much credit is left is unknown";
  }
  const full = formatAmount(quota, limit);
  const counted = unit === "daily_requests" ? `${full} requests` : full;
  const left = `${formatAmount(quota, remaining)} of ${counted} left${leftWhen(quota)}`;
  return resets_at === null || remaining >= limit
    ? left
    : `${left}, back to ${full} by ${formatMoment(resets_at)}`;
}

/** That nothing is left for `models`, for a quota whose `remaining` is 0. */
export function describeUsedUp({ read_at }: Quota, models: string, label: string): string {
  return read_at === null
    ? `Nothing is left for ${models} on your ${label} account.`
    : `Nothing was left for ${models} on your ${label} account as of ${formatMoment(read_at)}, and some may be back since then.`;
}

/** Why no number can be shown, for the provider with this label. */
export function describeUnknown(label: string, load: LlmUsageLoad): string {
  if (load.state === "loading") return "Checking how much is left…";
  if (load.state === "failed" && load.isKeyRejected) {
    return `${label} rejected your API key. Save a valid one in Settings › LLM account.`;
  }
  return load.state === "failed"
    ? `How much is left is unknown now: it could not be read from ${label}.`
    : `How much is left is unknown until ${label} reports it.`;
}
