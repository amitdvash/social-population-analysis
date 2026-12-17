import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { ApiError } from "../../../api/client";
import {
  Callout,
  KeyValueList,
  PageHeader,
  SectionCard,
  SelectField,
  TextInputField,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad, useReloadAfterChange } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import {
  loadRunChoices,
  OPENROUTER_MODELS,
  startQuestionnaireRun,
  type RunChoices,
  type RunParams,
} from "../api";
import { estimateCost, estimateRun, WORDS_PER_POST } from "../estimate";

// The form column's width in the Figma screen.
const FORM_WIDTH = 560;

const LLM_SOURCES = [
  { value: "ollama", label: "Free · Ollama (local model)" },
  { value: "openrouter", label: "Paid · OpenRouter (outside service)" },
];

const formatCost = (dollars: number) => (dollars < 0.01 ? "Under $0.01" : `$${dollars.toFixed(2)}`);

// A provider's model name may contain any separator, so the options go by position.
const optionsOf = <Item,>(items: Item[], label: (item: Item) => string) =>
  items.map((item, index) => ({ value: String(index), label: label(item) }));

function describeQuestionnaire({ title, items, scale }: RunChoices["questionnaires"][number]) {
  const scores = Object.keys(scale).map(Number);
  return `${title} (${items.length} items, ${Math.min(...scores)}–${Math.max(...scores)})`;
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError && error.code !== "http_error") return error.message;
  return "The run didn't start. Check your connection and try again.";
}

function RunForm({ projectId, choices }: { projectId: number; choices: RunChoices }) {
  const { questionnaires, datasets } = choices;
  const navigate = useNavigate();
  const reloadAfterChange = useReloadAfterChange();
  const [questionnaireIndex, setQuestionnaireIndex] = useState("");
  const [datasetIndex, setDatasetIndex] = useState("");
  const [source, setSource] = useState("ollama");
  const [modelIndex, setModelIndex] = useState("0");
  const [postsPerAuthor, setPostsPerAuthor] = useState("20");
  const [isStarting, setIsStarting] = useState(false);
  const [error, setError] = useState("");

  const chosen = <Item,>(items: Item[], index: string): Item | undefined =>
    index === "" ? undefined : items[Number(index)];
  const questionnaire = chosen(questionnaires, questionnaireIndex);
  const dataset = chosen(datasets, datasetIndex);
  const isOutside = source === "openrouter";
  const localModels = choices.models.filter(({ provider }) => provider === "ollama");
  const shownModels = isOutside ? OPENROUTER_MODELS : localModels;
  // OpenRouter is a mock (#69), so only a local model can start a run.
  const model = isOutside ? undefined : chosen(localModels, modelIndex);

  const posts = Number(postsPerAuthor);
  const postsAreValid = Number.isInteger(posts) && posts >= 1 && posts <= 200;
  const params: RunParams | null =
    questionnaire && dataset && model && postsAreValid
      ? {
          questionnaire_id: questionnaire.questionnaire_id,
          dataset_id: dataset.id,
          provider: model.provider,
          model: model.model,
          posts_per_author: posts,
        }
      : null;

  async function start(chosenParams: RunParams) {
    setError("");
    setIsStarting(true);
    try {
      await startQuestionnaireRun(projectId, chosenParams);
    } catch (caught) {
      setError(errorMessage(caught));
      setIsStarting(false);
      return;
    }
    navigate(`/projects/${projectId}/questionnaires`);
    await reloadAfterChange();
  }

  const authors = dataset?.report.authors_kept;
  const estimate =
    questionnaire && dataset && postsAreValid
      ? estimateRun(questionnaire, dataset, posts)
      : undefined;
  const summary = [
    { label: "Authors", value: authors === undefined ? "—" : formatCount(authors) },
    {
      label: "LLM calls",
      value: authors === undefined ? "—" : `Up to ${formatCount(authors)} (one per author)`,
    },
    { label: "Posts", value: estimate ? `Up to ${formatCount(estimate.posts)}` : "—" },
    { label: "Words", value: estimate ? `About ${formatCount(estimate.words)}` : "—" },
    {
      label: "Tokens",
      value: estimate
        ? `About ${formatCount(estimate.inputTokens)} in, ${formatCount(estimate.outputTokens)} out`
        : "—",
    },
  ];
  const costs = [
    ...localModels.map(({ label }) => ({ label, value: "Free" })),
    ...OPENROUTER_MODELS.map((outside) => ({
      label: outside.label,
      value: estimate ? formatCost(estimateCost(estimate, outside)) : "—",
    })),
  ];

  return (
    <Box
      sx={{
        display: "flex",
        flexDirection: { xs: "column", lg: "row" },
        alignItems: { xs: "stretch", lg: "flex-start" },
        gap: tokens.space.lg,
      }}
    >
      <Box
        sx={{
          width: { md: FORM_WIDTH },
          flexShrink: 0,
          display: "flex",
          flexDirection: "column",
          gap: tokens.space.lg,
        }}
      >
        <SelectField
          label="Questionnaire"
          placeholder="Choose a questionnaire"
          value={questionnaireIndex}
          onChange={setQuestionnaireIndex}
          options={optionsOf(questionnaires, describeQuestionnaire)}
        />
        <SelectField
          label="Dataset"
          placeholder="Choose a dataset"
          helperText={
            datasets.length === 0
              ? "This project has no datasets yet. Upload one under Datasets first."
              : undefined
          }
          value={datasetIndex}
          onChange={setDatasetIndex}
          options={optionsOf(
            datasets,
            ({ name, report }) => `${name} · ${formatCount(report.authors_kept)} authors`,
          )}
        />
        <SelectField
          label="Authors to score"
          disabled={!dataset}
          value="all"
          onChange={() => {}}
          options={[
            {
              value: "all",
              label:
                authors === undefined ? "All authors" : `All authors (${formatCount(authors)})`,
            },
          ]}
        />
        <TextInputField
          label="Posts per author"
          type="number"
          helperText="Each author's latest posts are sent to the LLM."
          error={
            postsPerAuthor !== "" && !postsAreValid
              ? "Enter a whole number from 1 to 200."
              : undefined
          }
          value={postsPerAuthor}
          onChange={setPostsPerAuthor}
        />
        <SelectField
          label="LLM"
          helperText={
            // docs/team-guide.md, the LLM section: a rough estimate for a server without a GPU.
            isOutside
              ? undefined
              : "Runs on our own server and is slow: roughly 30 to 60 seconds per author."
          }
          value={source}
          onChange={(value) => {
            setSource(value);
            setModelIndex("0");
          }}
          options={LLM_SOURCES}
        />
        <SelectField
          label="Model"
          value={shownModels.length > 0 ? modelIndex : ""}
          placeholder="No model is set up"
          onChange={setModelIndex}
          options={optionsOf<{ label: string }>(shownModels, ({ label }) => label)}
        />
        {isOutside ? (
          <Callout tone="warning">
            OpenRouter isn&apos;t connected yet, so this run can&apos;t start. Choose Ollama to run
            now. With OpenRouter, author posts will be sent to an outside service.
          </Callout>
        ) : (
          <Callout>Author posts are not sent to any outside service for this run.</Callout>
        )}
        {error && <Callout tone="warning">{error}</Callout>}
        <Box sx={{ display: "flex", justifyContent: "flex-end", gap: tokens.space.sm }}>
          <Button variant="outlined" component={Link} to={`/projects/${projectId}/questionnaires`}>
            Cancel
          </Button>
          <Button
            variant="contained"
            disabled={!params || isStarting}
            onClick={() => params && void start(params)}
          >
            Start run
          </Button>
        </Box>
      </Box>
      <Box
        sx={{
          flex: 1,
          minWidth: 0,
          display: "flex",
          flexDirection: "column",
          gap: tokens.space.lg,
        }}
      >
        <SectionCard title="Summary">
          <KeyValueList items={summary} />
          <Typography variant="small" sx={{ color: "text.secondary" }}>
            The run saves its questionnaire version, prompt, model and parameters, so the scores can
            be reproduced. Scores are research estimates, never a diagnosis.
          </Typography>
        </SectionCard>
        <SectionCard
          title="Estimated cost by model"
          description={`A rough estimate that assumes ${WORDS_PER_POST} words per post. Prices are OpenRouter's list prices on 17 Dec 2026.`}
        >
          <KeyValueList items={costs} />
        </SectionCard>
      </Box>
    </Box>
  );
}

/** Questionnaires › New run: what to score and with which LLM, with a summary of the run. */
export function RunQuestionnairePage() {
  const projectId = useProjectId();
  const { load, retry } = useLoad(["questionnaireRunChoices", projectId], () =>
    loadRunChoices(projectId),
  );

  return (
    <>
      <PageHeader
        breadcrumbs={[
          { label: "Questionnaires", to: `/projects/${projectId}/questionnaires` },
          { label: "New run" },
        ]}
        title="Run questionnaire"
        description="The LLM reads each author's latest posts and answers every item on the author's behalf."
      />
      <Loaded
        load={load}
        onRetry={retry}
        errorMessage="The questionnaires and datasets didn't load."
      >
        {(choices) => <RunForm projectId={projectId} choices={choices} />}
      </Loaded>
    </>
  );
}
