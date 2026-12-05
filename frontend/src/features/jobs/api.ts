export type RunStatus = "queued" | "running" | "done" | "doneWithSkipped" | "failed";

/** One background run of an analysis, as the Runs list shows it. */
export type Run = {
  id: number;
  name: string;
  dataset_name: string;
  status: RunStatus;
  /** Whole percent of the run's units (authors or posts) processed. */
  percent: number;
  /** One line about the progress, e.g. "1,240 / 4,120 authors". */
  progress_text: string;
  started_by: string;
  /** ISO 8601 date and time, with a timezone. */
  started_at: string;
};

/** Everything the run's page shows. */
export type RunDetails = Run & {
  authors_done: number;
  authors_total: number;
  batches_done: number;
  batches_total: number;
  batch_size: number;
  running_minutes: number;
  minutes_left: number | null;
  /** e.g. "Free", or "$14.20". */
  llm_cost: string;
  llm_cost_note: string;
  parameters: { label: string; value: string }[];
  log: { time: string; event: string }[];
};

const todayAt = (hours: number, minutes: number) => {
  const date = new Date();
  date.setHours(hours, minutes, 0, 0);
  return date.toISOString();
};

let mockRuns: Run[] = [
  {
    id: 14,
    name: "PHQ-9 questionnaire",
    dataset_name: "covid_healthcare_workers",
    status: "running",
    percent: 30,
    progress_text: "1,240 / 4,120 authors",
    started_by: "Noa Tal",
    started_at: todayAt(9, 12),
  },
  {
    id: 15,
    name: "Emotion analysis",
    dataset_name: "covid_healthcare_workers",
    status: "queued",
    percent: 0,
    progress_text: "Starting…",
    started_by: "Omri Hershkovich",
    started_at: todayAt(9, 15),
  },
  {
    id: 12,
    name: "GAD-7 questionnaire",
    dataset_name: "pandora_v1",
    status: "failed",
    percent: 33,
    progress_text: "Stopped at batch 34 of 103",
    started_by: "Noa Tal",
    started_at: "2026-12-04T10:00:00Z",
  },
  {
    id: 9,
    name: "Topic modeling",
    dataset_name: "covid_healthcare_workers",
    status: "done",
    percent: 100,
    progress_text: "812,430 posts",
    started_by: "Noa Tal",
    started_at: "2026-12-01T10:00:00Z",
  },
  {
    id: 8,
    name: "PSS-10 questionnaire",
    dataset_name: "covid_healthcare_workers",
    status: "doneWithSkipped",
    percent: 100,
    progress_text: "18 authors skipped",
    started_by: "Dana Levi",
    started_at: "2026-11-28T10:00:00Z",
  },
];

function findRun(runId: number): Run {
  const run = mockRuns.find((candidate) => candidate.id === runId);
  if (!run) throw new Error("404");
  return run;
}

function setStatus(runId: number, status: RunStatus) {
  mockRuns = mockRuns.map((run) => (run.id === runId ? { ...run, status } : run));
}

// Mocks of the jobs endpoints (#39 builds the jobs table; the API comes after it).
export async function listRuns(projectId: number): Promise<Run[]> {
  void projectId;
  return mockRuns;
}

/** Queued and running runs, the count on the Runs menu item. */
export async function countActiveRuns(projectId: number): Promise<number> {
  const runs = await listRuns(projectId);
  return runs.filter((run) => run.status === "queued" || run.status === "running").length;
}

export async function getRun(projectId: number, runId: number): Promise<RunDetails> {
  void projectId;
  const run = findRun(runId);
  return {
    ...run,
    authors_done: 1240,
    authors_total: 4120,
    batches_done: 12,
    batches_total: 42,
    batch_size: 100,
    running_minutes: 108,
    minutes_left: 240,
    llm_cost: "Free",
    llm_cost_note: "OpenRouter free model",
    parameters: [
      { label: "Questionnaire", value: "PHQ-9 · version 1" },
      { label: "Dataset", value: `${run.dataset_name} (20 Nov 2026)` },
      { label: "Authors", value: "All authors (4,120)" },
      { label: "Posts per author", value: "20 · random sample · seed 42" },
      { label: "LLM", value: "OpenRouter · free model · temperature 0" },
      { label: "Prompt version", value: "v3" },
    ],
    log: [
      { time: "09:12", event: "Run queued" },
      { time: "09:12", event: "Started on worker 2" },
      { time: "09:41", event: "Batch 4 retried (provider rate limit)" },
      { time: "10:57", event: "Batch 12 finished · 1,200 authors saved" },
    ],
  };
}

/** Stops a queued or running run; finished batches stay saved. */
export async function cancelRun(projectId: number, runId: number): Promise<void> {
  void projectId;
  findRun(runId);
  setStatus(runId, "failed");
}

/** Continues a failed run from its last finished batch. */
export async function resumeRun(projectId: number, runId: number): Promise<void> {
  void projectId;
  findRun(runId);
  setStatus(runId, "running");
}
