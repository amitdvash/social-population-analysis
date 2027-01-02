import type { FakeRoutes } from "../../api/fakeApi";
import type { PostScope, SelectionCount } from "../../shared/runScope";
import type { ListedQuestionnaireRun, RunChoices } from "./api";

export const bigFive: RunChoices["questionnaires"][number] = {
  questionnaire_id: "big_five_demo",
  version: 1,
  title: "Big Five",
  language: "en",
  scale: { "1": "Very inaccurate", "3": "Neither", "5": "Very accurate" },
  items: [
    { item_id: "e1", text: "I am talkative." },
    { item_id: "o1", text: "I like new ideas." },
  ],
  traits: ["extraversion", "openness"],
};
export const localModel: RunChoices["models"][number] = {
  provider: "ollama",
  provider_label: "Ollama",
  model: "llama3.1:8b",
  model_id: "ollama/llama3.1:8b",
  label: "Llama 3.1 8B (local)",
  price: "free",
  free_requests_per_day: null,
  free_tokens_per_day: null,
  sends_posts_out: false,
  is_tested: true,
  unavailable_code: null,
  unavailable_reason: null,
  reasoning_levels: [],
  text_sizes: ["standard"],
};
export const groqModel: RunChoices["models"][number] = {
  provider: "groq",
  provider_label: "Groq",
  model: "openai/gpt-oss-120b",
  model_id: "gpt-oss-120b",
  label: "GPT-OSS 120B",
  price: "free_up_to_daily_limit",
  free_requests_per_day: 100,
  free_tokens_per_day: 200000,
  sends_posts_out: true,
  is_tested: true,
  unavailable_code: null,
  unavailable_reason: null,
  reasoning_levels: [{ level: "low", max_reply_tokens: 2048 }],
  text_sizes: ["standard"],
};
export const freeModel: RunChoices["models"][number] = {
  ...groqModel,
  provider: "openrouter",
  provider_label: "OpenRouter",
  model: "z-ai/glm-5.3:free",
  model_id: "glm-5.3",
  label: "GLM 5.3",
  price: "free",
  free_requests_per_day: 50,
  free_tokens_per_day: null,
};
export const lockedModel: RunChoices["models"][number] = {
  ...groqModel,
  provider: "openrouter",
  provider_label: "OpenRouter",
  price: "paid",
  free_requests_per_day: null,
  free_tokens_per_day: null,
  unavailable_code: "missing_key",
  unavailable_reason: "This model needs your own OpenRouter API key.",
};
export const untestedModel: RunChoices["models"][number] = {
  ...lockedModel,
  model: "maker/quartz-30b:v1",
  model_id: "openrouter/maker/quartz-30b:v1",
  label: "Maker: Quartz 30B",
  is_tested: false,
  unavailable_code: null,
  unavailable_reason: null,
};
/** It lets a run choose its reasoning level and its text per author. */
export const flexibleModel: RunChoices["models"][number] = {
  ...lockedModel,
  label: "GPT-OSS 120B (paid)",
  unavailable_code: null,
  unavailable_reason: null,
  reasoning_levels: [
    { level: "low", max_reply_tokens: 4096 },
    { level: "medium", max_reply_tokens: 8192 },
    { level: "high", max_reply_tokens: 16384 },
  ],
  text_sizes: ["standard", "long"],
};
export const dataset: RunChoices["datasets"][number] = {
  id: 2,
  project_id: 1,
  name: "covid_healthcare_workers",
  uploaded_by: { user_id: 1, full_name: "Noa Tal" },
  created_at: "2026-12-01T09:00:00Z",
  report: {
    authors_read: 4200,
    authors_kept: 4120,
    posts_read: 90000,
    posts_kept: 88000,
    rejected_authors: {},
    rejected_posts: {},
    population_counts: { Doctors: 2310, Nurses: 1810 },
    authors_without_population: 0,
  },
};

export const succeeded: ListedQuestionnaireRun = {
  id: 12,
  project_id: 1,
  type: "questionnaire",
  title: "Big Five · covid_tweets",
  params: {
    questionnaire_id: "big_five_demo",
    dataset_id: 2,
    provider: "ollama",
    model: "llama3.1:8b",
    posts_per_author: 20,
  },
  status: "succeeded",
  progress: { done: 4120, total: null },
  error: null,
  requested_by: { user_id: 1, full_name: "Noa Tal" },
  attempt: 1,
  created_at: "2026-11-29T10:00:00Z",
  queued_at: "2026-11-29T10:00:00Z",
  started_at: "2026-11-29T15:00:00Z",
  finished_at: "2026-11-29T18:00:00Z",
  selection: null,
};

const pageOf = (items: unknown[]) => ({
  status: 200,
  body: { items, total: items.length, page: 1, page_size: 100 },
});

export const postScope: PostScope = {
  first_post_day: "2020-03-01",
  last_post_day: "2021-12-31",
  languages: [
    { language: "en", posts: 60000 },
    { language: "he", posts: 28000 },
  ],
};
export const everyPost: SelectionCount = {
  authors: 4120,
  posts: 88000,
  populations: [
    { population: "Doctors", authors: 2310, posts: 50000 },
    { population: "Nurses", authors: 1810, posts: 38000 },
  ],
};

/** The answers both run screens load, for project 1. */
export const choicesRoutes: FakeRoutes = {
  "GET /api/questionnaires": { status: 200, body: [bigFive] },
  "GET /api/questionnaires/models": { status: 200, body: [localModel] },
  "GET /api/questionnaires/run-limits": {
    status: 200,
    body: {
      default_posts_per_author: 20,
      text_limits: {
        standard: { max_posts_bytes: 12000, max_posts_per_author: 80 },
        long: { max_posts_bytes: 48000, max_posts_per_author: 320 },
      },
      default_min_words: 30,
      max_min_words: 1000,
    },
  },
  "GET /api/projects/1/datasets": pageOf([dataset]),
  "GET /api/projects/1/datasets/2/post-scope": { status: 200, body: postScope },
  "POST /api/projects/1/datasets/2/selection-count": { status: 200, body: everyPost },
};

export const runsRoute = (runs: unknown[]): FakeRoutes => ({
  "GET /api/projects/1/jobs": pageOf(runs),
});
