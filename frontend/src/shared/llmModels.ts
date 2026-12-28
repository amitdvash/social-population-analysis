import type { components } from "../api/schema";

type Offered = Pick<components["schemas"]["ModelOut"], "price" | "unavailable_code">;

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
