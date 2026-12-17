import type { OutsideModel, RunChoices } from "./api";

/** Assumed, because the API doesn't count a dataset's words; the form says so. */
export const WORDS_PER_POST = 25;
// The usual rule of thumb for English; Hebrew takes more tokens per word.
const TOKENS_PER_WORD = 4 / 3;
// What fits in MAX_POSTS_BYTES (backend questionnaires/constants.py), at 6 bytes per word.
const MAX_WORDS_PER_AUTHOR = 2000;
// The prompt's fixed text is about 1,000 characters.
const INSTRUCTION_TOKENS = 250;
// A 50-item reply takes about 600 tokens (backend clients/llm/ollama.py).
const REPLY_TOKENS_PER_ITEM = 12;

export type RunEstimate = {
  posts: number;
  words: number;
  inputTokens: number;
  outputTokens: number;
};

const countWords = (text: string) => text.split(/\s+/).length;

/** Roughly what a run over the whole dataset sends to the LLM and gets back. */
export function estimateRun(
  { items }: RunChoices["questionnaires"][number],
  { report }: RunChoices["datasets"][number],
  postsPerAuthor: number,
): RunEstimate {
  const authors = report.authors_kept;
  const posts = Math.min(authors * postsPerAuthor, report.posts_kept);
  const words = Math.min(posts * WORDS_PER_POST, authors * MAX_WORDS_PER_AUTHOR);
  const itemWords = items.reduce((total, item) => total + countWords(item.text), 0);
  return {
    posts,
    words,
    inputTokens: Math.round(
      words * TOKENS_PER_WORD + authors * (INSTRUCTION_TOKENS + itemWords * TOKENS_PER_WORD),
    ),
    outputTokens: authors * items.length * REPLY_TOKENS_PER_ITEM,
  };
}

/** In US dollars. */
export const estimateCost = (
  { inputTokens, outputTokens }: RunEstimate,
  { input_price, output_price }: OutsideModel,
) => (inputTokens * input_price + outputTokens * output_price) / 1_000_000;
