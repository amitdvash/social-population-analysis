import type { ResumeOption } from "./runs";

/** A ready outside provider that uses the user's own account; `overrides` changes single fields. */
export const aResumeOption = (overrides: Partial<ResumeOption> = {}): ResumeOption => ({
  provider: "groq",
  provider_label: "Groq",
  model: "openai/gpt-oss-20b",
  label: "GPT-OSS 20B",
  price: "free_up_to_daily_limit",
  sends_posts_out: true,
  needs_own_key: true,
  unavailable_code: null,
  unavailable_reason: null,
  is_current: false,
  ...overrides,
});
