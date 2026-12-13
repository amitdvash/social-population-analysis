import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import {
  Callout,
  FormDialog,
  KeyValueList,
  PageHeader,
  SectionCard,
  SelectField,
  TextInputField,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import {
  authorsToScore,
  estimateCost,
  listQuestionnaires,
  listRunDatasets,
  SAMPLE_SIZE,
  startQuestionnaireRun,
  type CostEstimate,
  type RunSettings,
} from "../api";

// The form column's width in the Figma screen.
const FORM_WIDTH = 560;
// Rough seconds per author, from test runs: free models are rate-limited and slower.
const SECONDS_PER_AUTHOR = { free: 5.25, paid: 0.6 };

function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `About ${Math.max(minutes, 1)} minutes`;
  const hours = Math.round(minutes / 60);
  return hours === 1 ? "About 1 hour" : `About ${hours} hours`;
}

function formatTokens(tokens: number): string {
  return tokens >= 1_000_000
    ? `About ${(tokens / 1_000_000).toFixed(1)} million`
    : `About ${formatCount(Math.round(tokens / 1000) * 1000)}`;
}

/** Questionnaires › New run: what to score and with which LLM, with a summary of the run. */
export function RunQuestionnairePage() {
  const projectId = useProjectId();
  const navigate = useNavigate();
  const { load, retry } = useLoad(["runQuestionnaireChoices", projectId], () =>
    Promise.all([listQuestionnaires(), listRunDatasets(projectId)]),
  );
  const [questionnaireId, setQuestionnaireId] = useState("");
  const [datasetId, setDatasetId] = useState("");
  const [authors, setAuthors] = useState("all");
  const [postsPerAuthor, setPostsPerAuthor] = useState("20");
  const [llm, setLlm] = useState<RunSettings["llm"]>("free");
  const [estimate, setEstimate] = useState<CostEstimate | null>(null);
  const [isStarting, setIsStarting] = useState(false);

  const posts = Number(postsPerAuthor);
  const postsError =
    postsPerAuthor !== "" && !(Number.isInteger(posts) && posts >= 1 && posts <= 200)
      ? "Enter a whole number from 1 to 200."
      : undefined;
  const settings: RunSettings | null =
    questionnaireId && datasetId && postsPerAuthor && !postsError
      ? {
          questionnaireId: Number(questionnaireId),
          datasetId: Number(datasetId),
          authors,
          postsPerAuthor: posts,
          llm,
        }
      : null;

  async function start(chosen: RunSettings) {
    setIsStarting(true);
    try {
      await startQuestionnaireRun(projectId, chosen);
      navigate(`/projects/${projectId}/questionnaires`);
    } finally {
      setIsStarting(false);
    }
  }

  async function submit() {
    if (!settings) return;
    if (settings.llm === "paid") {
      setEstimate(await estimateCost(projectId, settings));
    } else {
      await start(settings);
    }
  }

  return (
    <>
      <PageHeader
        breadcrumbs={[
          { label: "Questionnaires", to: `/projects/${projectId}/questionnaires` },
          { label: "New run" },
        ]}
        title="Run questionnaire"
        description="The LLM reads a sample of each author's posts and answers every item on the author's behalf."
      />
      <Loaded
        load={load}
        onRetry={retry}
        errorMessage="The questionnaires and datasets didn't load."
      >
        {([questionnaires, datasets]) => {
          const dataset = datasets.find((candidate) => String(candidate.id) === datasetId);
          const authorCount = dataset ? authorsToScore(dataset, authors) : null;
          const summary = [
            { label: "Authors", value: authorCount === null ? "—" : formatCount(authorCount) },
            {
              label: "Posts sent",
              value:
                authorCount === null || postsError || !postsPerAuthor
                  ? "—"
                  : `${formatCount(authorCount * posts)} (${posts} per author)`,
            },
            {
              label: "LLM calls",
              value: authorCount === null ? "—" : `${formatCount(authorCount)} (one per author)`,
            },
            {
              label: "Estimated time",
              value:
                authorCount === null ? "—" : formatDuration(authorCount * SECONDS_PER_AUTHOR[llm]),
            },
            { label: "Cost", value: llm === "free" ? "Free" : "See estimate before start" },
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
                  helperText="From the questionnaire library."
                  value={questionnaireId}
                  onChange={setQuestionnaireId}
                  options={questionnaires.map((questionnaire) => ({
                    value: String(questionnaire.id),
                    label: `${questionnaire.name} · ${questionnaire.measures} (${questionnaire.items.length} items, ${questionnaire.scale_min}–${questionnaire.scale_max})`,
                  }))}
                />
                <SelectField
                  label="Dataset"
                  placeholder="Choose a dataset"
                  value={datasetId}
                  onChange={(value) => {
                    setDatasetId(value);
                    setAuthors("all");
                  }}
                  options={datasets.map((candidate) => ({
                    value: String(candidate.id),
                    label: `${candidate.name} · ${formatCount(candidate.authors)} authors`,
                  }))}
                />
                <SelectField
                  label="Authors to score"
                  helperText="Or one population, or a random sample of authors."
                  disabled={!dataset}
                  value={authors}
                  onChange={setAuthors}
                  options={[
                    {
                      value: "all",
                      label: dataset
                        ? `All authors (${formatCount(dataset.authors)})`
                        : "All authors",
                    },
                    ...(dataset?.populations ?? []).map((population) => ({
                      value: population.name,
                      label: `${population.name} only (${formatCount(population.authors)})`,
                    })),
                    { value: "sample", label: `Random sample (${SAMPLE_SIZE})` },
                  ]}
                />
                <TextInputField
                  label="Posts per author"
                  type="number"
                  helperText="A random sample of each author's posts is sent to the LLM."
                  error={postsError}
                  value={postsPerAuthor}
                  onChange={setPostsPerAuthor}
                />
                <SelectField
                  label="LLM"
                  helperText={
                    llm === "free"
                      ? "Free models are slower and give lower-quality answers."
                      : "Uses the API key in Settings › LLM account; you pay the token cost."
                  }
                  value={llm}
                  onChange={(value) => setLlm(value as RunSettings["llm"])}
                  options={[
                    { value: "free", label: "Free · OpenRouter free model" },
                    { value: "paid", label: "Paid · my OpenRouter account" },
                  ]}
                />
                <Callout>
                  Author posts are sent to OpenRouter for this run. Datasets and results stay on the
                  university server.
                </Callout>
                <Box sx={{ display: "flex", justifyContent: "flex-end", gap: tokens.space.sm }}>
                  <Button
                    variant="outlined"
                    component={Link}
                    to={`/projects/${projectId}/questionnaires`}
                  >
                    Cancel
                  </Button>
                  <Button variant="contained" disabled={!settings || isStarting} onClick={submit}>
                    Start run
                  </Button>
                </Box>
              </Box>
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <SectionCard title="Summary">
                  <KeyValueList items={summary} />
                  <Typography variant="small" sx={{ color: "text.secondary" }}>
                    The run saves its questionnaire version, prompt, model and parameters, so the
                    scores can be reproduced.
                  </Typography>
                </SectionCard>
              </Box>
            </Box>
          );
        }}
      </Loaded>
      <FormDialog
        open={estimate !== null}
        title="Estimated cost"
        description="This run uses a paid model on your OpenRouter account."
        cancelLabel="Change settings"
        confirmLabel="Start paid run"
        onConfirm={() => (settings ? start(settings) : undefined)}
        onCancel={() => setEstimate(null)}
      >
        {estimate && (
          <>
            <KeyValueList
              items={[
                { label: "Posts sent", value: formatCount(estimate.posts_sent) },
                { label: "Input tokens", value: formatTokens(estimate.input_tokens) },
                { label: "Estimated cost", value: `About $${estimate.cost_usd.toFixed(2)}` },
              ]}
            />
            <Callout tone="warning">
              To lower the cost, score fewer authors (one population or a sample) or send fewer
              posts per author.
            </Callout>
          </>
        )}
      </FormDialog>
    </>
  );
}
