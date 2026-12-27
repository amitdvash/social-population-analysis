import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import {
  Callout,
  KeyValueList,
  PageHeader,
  SectionCard,
  SelectField,
  TextInputField,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { messageOf } from "../../../shared/apiErrors";
import {
  authorGroups,
  chooseAuthors,
  isValidChoice,
  type GroupPick,
} from "../../../shared/authorsToScore";
import { AuthorsToScoreField } from "../../../shared/AuthorsToScoreField";
import { useNotReadyReason } from "../../../shared/features";
import { formatCount } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { NotReadyCallout } from "../../../shared/NotReadyCallout";
import { REFRESH_MS } from "../../../shared/runs";
import { useLoad, useReloadAfterChange } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { loadRunChoices, startQuestionnaireRun, type RunChoices, type RunParams } from "../api";
import { estimateRun, WORDS_PER_POST } from "../estimate";
import { scaleRange } from "../scores";

// The form column's width in the Figma screen.
const FORM_WIDTH = 560;

// Choices are kept by key, not by position: a reload of the lists can move every position.
const optionsOf = <Item,>(
  items: Item[],
  key: (item: Item) => string,
  label: (item: Item) => string,
) => items.map((item) => ({ value: key(item), label: label(item) }));

const questionnaireKey = (item: RunChoices["questionnaires"][number]) => item.questionnaire_id;
const datasetKey = (item: RunChoices["datasets"][number]) => String(item.id);
// A model's name may contain any separator.
const modelKey = ({ provider, model }: RunChoices["models"][number]) =>
  JSON.stringify([provider, model]);

const describeQuestionnaire = (questionnaire: RunChoices["questionnaires"][number]) =>
  `${questionnaire.title} (${questionnaire.items.length} items, ${scaleRange(questionnaire)})`;

function RunForm({ projectId, choices }: { projectId: number; choices: RunChoices }) {
  const { questionnaires, datasets, models, limits } = choices;
  const navigate = useNavigate();
  const reloadAfterChange = useReloadAfterChange();
  const [questionnaireId, setQuestionnaireId] = useState("");
  const [datasetId, setDatasetId] = useState("");
  // Empty until a model is chosen; the first one that is ready shows until then.
  const [chosenModel, setChosenModel] = useState("");
  const [postsPerAuthor, setPostsPerAuthor] = useState(String(limits.default_posts_per_author));
  const [everyone, setEveryone] = useState(true);
  const [picks, setPicks] = useState<Record<string, GroupPick>>({});
  const [isStarting, setIsStarting] = useState(false);
  const [error, setError] = useState("");
  const notReady = useNotReadyReason("questionnaires");

  const questionnaire = questionnaires.find((item) => questionnaireKey(item) === questionnaireId);
  const dataset = datasets.find((item) => datasetKey(item) === datasetId);
  const groups = dataset ? authorGroups(dataset.report) : [];
  const authorsChoice = chooseAuthors(groups, picks, everyone);

  // Another dataset has other populations, so the choice starts again from every author.
  function chooseDataset(id: string) {
    setDatasetId(id);
    setEveryone(true);
    setPicks({});
  }
  const model = chosenModel
    ? models.find((item) => modelKey(item) === chosenModel)
    : (models.find((item) => item.unavailable_reason === null) ?? models[0]);

  const posts = Number(postsPerAuthor);
  const maxPosts = limits.max_posts_per_author;
  const postsAreValid = Number.isInteger(posts) && posts >= 1 && posts <= maxPosts;
  const params: RunParams | null =
    questionnaire &&
    dataset &&
    model &&
    model.unavailable_reason === null &&
    postsAreValid &&
    isValidChoice(authorsChoice)
      ? {
          questionnaire_id: questionnaire.questionnaire_id,
          dataset_id: dataset.id,
          provider: model.provider,
          model: model.model,
          posts_per_author: posts,
          ...(authorsChoice.populations && { populations: authorsChoice.populations }),
        }
      : null;

  async function start(chosenParams: RunParams) {
    setError("");
    setIsStarting(true);
    try {
      await startQuestionnaireRun(projectId, chosenParams);
    } catch (caught) {
      setError(messageOf(caught, "The run didn't start. Check your connection and try again."));
      setIsStarting(false);
      return;
    }
    navigate(`/projects/${projectId}/questionnaires`);
    await reloadAfterChange();
  }

  const authors = dataset && isValidChoice(authorsChoice) ? authorsChoice.authors : undefined;
  const estimate =
    questionnaire && dataset && postsAreValid && authors !== undefined
      ? estimateRun(questionnaire, dataset, posts, authors)
      : undefined;
  const summary = [
    {
      label: "Authors",
      value:
        authors === undefined
          ? "—"
          : `${formatCount(authors)}${authorsChoice.description && ` (${authorsChoice.description})`}`,
    },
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
          value={questionnaire ? questionnaireId : ""}
          onChange={setQuestionnaireId}
          options={optionsOf(questionnaires, questionnaireKey, describeQuestionnaire)}
        />
        <SelectField
          label="Dataset"
          placeholder="Choose a dataset"
          helperText={
            datasets.length === 0
              ? "This project has no datasets yet. Upload one under Datasets first."
              : undefined
          }
          value={dataset ? datasetId : ""}
          onChange={chooseDataset}
          options={optionsOf(
            datasets,
            datasetKey,
            ({ name, report }) => `${name} · ${formatCount(report.authors_kept)} authors`,
          )}
        />
        <AuthorsToScoreField
          groups={groups}
          everyone={everyone}
          onEveryoneChange={setEveryone}
          picks={picks}
          onPickChange={(key, pick) => setPicks((current) => ({ ...current, [key]: pick }))}
          errors={authorsChoice.errors}
        />
        <TextInputField
          label="Posts per author"
          type="number"
          helperText="Each author's latest posts are sent to the LLM, as many as fit in its text limit."
          error={
            postsPerAuthor !== "" && !postsAreValid
              ? `Enter a whole number from 1 to ${maxPosts}.`
              : undefined
          }
          value={postsPerAuthor}
          onChange={setPostsPerAuthor}
        />
        <SelectField
          label="LLM"
          helperText={
            model && !model.sends_posts_out
              ? "Runs on our own server and is slow: it can take minutes per author."
              : undefined
          }
          value={model ? modelKey(model) : ""}
          placeholder={models.length > 0 ? "Choose a model" : "No model is set up"}
          onChange={setChosenModel}
          options={models.map((item) => ({
            value: modelKey(item),
            label: item.unavailable_reason === null ? item.label : `${item.label} · not ready`,
            disabled: item.unavailable_reason !== null,
          }))}
        />
        {model?.unavailable_reason && (
          <Callout tone="warning">
            {model.unavailable_reason} This page checks again every few seconds.
          </Callout>
        )}
        {model &&
          (model.sends_posts_out ? (
            <Callout tone="warning">
              Author posts will be sent to an outside service for this run.
            </Callout>
          ) : (
            <Callout>Author posts are not sent to any outside service for this run.</Callout>
          ))}
        {/* The chosen model's own reason, above, already says the same. */}
        {notReady && !model?.unavailable_reason && <NotReadyCallout reason={notReady} />}
        {error && <Callout tone="warning">{error}</Callout>}
        <Box sx={{ display: "flex", justifyContent: "flex-end", gap: tokens.space.sm }}>
          <Button variant="outlined" component={Link} to={`/projects/${projectId}/questionnaires`}>
            Cancel
          </Button>
          <Button
            variant="contained"
            disabled={!params || isStarting || notReady !== null}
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
            Words and tokens are a rough estimate that assumes {WORDS_PER_POST} words per post.
          </Typography>
          <Typography variant="small" sx={{ color: "text.secondary" }}>
            The run saves its questionnaire version, prompt, model and parameters, so the scores can
            be reproduced. Scores are research estimates, never a diagnosis.
          </Typography>
        </SectionCard>
      </Box>
    </Box>
  );
}

/** Questionnaires › New run: what to score and with which LLM, with a summary of the run. */
export function RunQuestionnairePage() {
  const projectId = useProjectId();
  const { load, retry } = useLoad(
    ["questionnaireRunChoices", projectId],
    () => loadRunChoices(projectId),
    {
      refreshAfter: ({ models }) =>
        models.some((model) => model.unavailable_reason !== null) ? REFRESH_MS : false,
    },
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
