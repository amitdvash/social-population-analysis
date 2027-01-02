import type { SelectionCount } from "../../shared/runScope";
import type { PopulationChoice, RunChoices } from "./api";

/** Assumed, because the API doesn't count a dataset's words; the form says so. */
export const WORDS_PER_POST = 25;
// The usual rule of thumb for English; Hebrew takes more tokens per word.
const TOKENS_PER_WORD = 4 / 3;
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

/**
 * What the run reads of each chosen population: its sample or its matching authors, and the
 * posts that match them. With no population chosen, everything the count found, as one.
 */
const chosenGroups = (count: SelectionCount, populations: PopulationChoice[] | undefined) =>
  populations?.map(({ population, authors }) => {
    const matching = count.populations.find((row) => row.population === population);
    return { authors: authors ?? matching?.authors ?? 0, posts: matching?.posts ?? 0 };
  }) ?? [count];

/** The authors a run scores: those the count found, or a population's sample of them. */
export const countAuthorsToScore = (
  count: SelectionCount,
  populations: PopulationChoice[] | undefined,
): number => chosenGroups(count, populations).reduce((total, group) => total + group.authors, 0);

/**
 * Roughly what a run sends to the LLM and gets back. `count` is what its scope matches before
 * samples, so each population sends at most its own matching posts.
 */
export function estimateRun(
  { items }: RunChoices["questionnaires"][number],
  postsPerAuthor: number,
  count: SelectionCount,
  populations: PopulationChoice[] | undefined,
): RunEstimate {
  const authors = countAuthorsToScore(count, populations);
  const posts = chosenGroups(count, populations).reduce(
    (total, group) => total + Math.min(group.authors * postsPerAuthor, group.posts),
    0,
  );
  const words = posts * WORDS_PER_POST;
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
