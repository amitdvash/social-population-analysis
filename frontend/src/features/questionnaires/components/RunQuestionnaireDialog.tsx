import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { useNavigate } from "react-router";

import {
  Callout,
  FormDialog,
  KeyValueList,
  SelectField,
  TextInputField,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { messageOf } from "../../../shared/apiErrors";
import { useNotReadyReason } from "../../../shared/features";
import { formatCount } from "../../../shared/format";
import { NotReadyCallout } from "../../../shared/NotReadyCallout";
import { WHOLE_DATASET, type RunScope } from "../../../shared/runScope";
import { RunScopeSection } from "../../../shared/RunScopeSection";
import { SendPostsDialog } from "../../../shared/SendPostsDialog";
import { useReloadAfterChange } from "../../../shared/useLoad";
import { useRunScope } from "../../../shared/useRunScope";
import { startQuestionnaireRun, type RunChoices, type RunParams } from "../api";
import { countAuthorsToScore, estimateRun, WORDS_PER_POST } from "../estimate";
import { scaleRange } from "../scores";
import {
  describeCharacters,
  settingsFor,
  type ReasoningLevel,
  type TextSize,
} from "../runSettings";
import { ModelField } from "./ModelField";
import { ModelSettingsFields } from "./ModelSettingsFields";

// Choices are kept by key, not by position: a reload of the lists can move every position.
const optionsOf = <Item,>(
  items: Item[],
  key: (item: Item) => string,
  label: (item: Item) => string,
) => items.map((item) => ({ value: key(item), label: label(item) }));

const questionnaireKey = (item: RunChoices["questionnaires"][number]) => item.questionnaire_id;
const datasetKey = (item: RunChoices["datasets"][number]) => String(item.id);

const describeQuestionnaire = (questionnaire: RunChoices["questionnaires"][number]) =>
  `${questionnaire.title} (${questionnaire.items.length} items, ${scaleRange(questionnaire)})`;

type RunQuestionnaireDialogProps = {
  projectId: number;
  choices: RunChoices;
  onClose: () => void;
};

/** Starts a questionnaire on what the researcher chooses, then opens the new run. */
export function RunQuestionnaireDialog({
  projectId,
  choices,
  onClose,
}: RunQuestionnaireDialogProps) {
  const { questionnaires, datasets, models, limits } = choices;
  const navigate = useNavigate();
  const reloadAfterChange = useReloadAfterChange();
  const [questionnaireId, setQuestionnaireId] = useState("");
  const [datasetId, setDatasetId] = useState("");
  // Undefined until a model is chosen; the first local one that is ready shows until then.
  const [chosenModel, setChosenModel] = useState<RunChoices["models"][number]>();
  // Kept when the model changes, and used only where the chosen model offers them.
  const [chosenLevel, setChosenLevel] = useState<ReasoningLevel>();
  const [chosenText, setChosenText] = useState<TextSize>("standard");
  const [postsPerAuthor, setPostsPerAuthor] = useState(String(limits.default_posts_per_author));
  const [minWords, setMinWords] = useState(String(limits.default_min_words));
  const [scope, setScope] = useState<RunScope>(WHOLE_DATASET);
  const [error, setError] = useState("");
  // The run that waits for the user's yes to send posts out, as it was when they pressed
  // Start run: the lists behind it reload by themselves.
  const [confirming, setConfirming] = useState<{
    params: RunParams;
    model: RunChoices["models"][number];
    authors: number | undefined;
  }>();
  const notReady = useNotReadyReason("questionnaires");

  const questionnaire = questionnaires.find((item) => questionnaireKey(item) === questionnaireId);
  const dataset = datasets.find((item) => datasetKey(item) === datasetId);
  const { params: chosenScope, count, populations } = useRunScope(dataset, scope);

  // A refusal to start answers the choice as it was, so any change to it clears the error.
  const change =
    <Value,>(set: (value: Value) => void) =>
    (value: Value) => {
      set(value);
      setError("");
    };
  // Another dataset has other populations, days and languages.
  function chooseDataset(id: string) {
    setDatasetId(id);
    setScope(WHOLE_DATASET);
  }
  // Posts leave the server only when the user chose a model that sends them out.
  const localModels = models.filter((item) => !item.sends_posts_out);
  const model = chosenModel
    ? models.find(
        ({ provider, model }) => provider === chosenModel.provider && model === chosenModel.model,
      )
    : (localModels.find((item) => item.unavailable_code === null) ?? localModels[0]);

  const settings = model && settingsFor(model, chosenLevel, chosenText);
  const textLimit = limits.text_limits[settings?.text ?? "standard"];

  const posts = Number(postsPerAuthor);
  const maxPosts = textLimit.max_posts_per_author;
  const postsAreValid = Number.isInteger(posts) && posts >= 1 && posts <= maxPosts;
  const words = Number(minWords);
  const maxWords = limits.max_min_words;
  const wordsAreValid = Number.isInteger(words) && words >= 1 && words <= maxWords;
  const params: RunParams | null =
    questionnaire &&
    dataset &&
    model &&
    settings &&
    model.unavailable_code === null &&
    postsAreValid &&
    wordsAreValid &&
    chosenScope
      ? {
          questionnaire_id: questionnaire.questionnaire_id,
          dataset_id: dataset.id,
          provider: model.provider,
          model: model.model,
          ...(settings.reasoning && { reasoning: settings.reasoning.level }),
          text_per_author: settings.text,
          posts_per_author: posts,
          min_words: words,
          ...chosenScope,
        }
      : null;

  async function startRun(params: RunParams) {
    setError("");
    try {
      const started = await startQuestionnaireRun(projectId, params);
      navigate(`/projects/${projectId}/runs/${started.id}`);
      // The run page and the menu's count need fresh data; this page is already left.
      void reloadAfterChange();
    } catch (caught) {
      setError(messageOf(caught, "The run didn't start. Check your connection and try again."));
      setConfirming(undefined);
    }
  }

  const matching = chosenScope && count?.load.state === "done" ? count.load.data : undefined;
  const authors = matching && countAuthorsToScore(matching, populations);
  const estimate =
    questionnaire && matching && postsAreValid
      ? estimateRun(questionnaire, posts, matching, populations)
      : undefined;
  const hasLevels = Boolean(model?.reasoning_levels?.length);
  // Without levels an outside model may still reason by its own default, and the user may pay.
  const mayReason = hasLevels || model?.sends_posts_out;
  const reasoningOut = hasLevels ? ", plus reasoning" : ", plus any reasoning";
  const summary = [
    {
      label: "Authors",
      value: authors === undefined ? "—" : formatCount(authors),
    },
    {
      label: "LLM calls",
      value: authors === undefined ? "—" : `Up to ${formatCount(authors)} (one per author)`,
    },
    { label: "Posts", value: estimate ? `Up to ${formatCount(estimate.posts)}` : "—" },
    {
      label: "Text per author",
      value: `Up to about ${describeCharacters(textLimit.max_posts_bytes)}`,
    },
    { label: "Words", value: estimate ? `About ${formatCount(estimate.words)}` : "—" },
    {
      label: "Tokens",
      value: estimate
        ? `About ${formatCount(estimate.inputTokens)} in, ${formatCount(estimate.outputTokens)} out${mayReason ? reasoningOut : ""}`
        : "—",
    },
  ];

  function submit() {
    if (!params || !model) return;
    if (!model.sends_posts_out) return startRun(params);
    setConfirming({ params, model, authors });
  }

  return (
    <FormDialog
      open
      title="Run questionnaire"
      description="The LLM reads each author's latest posts and answers every item on the author's behalf. It runs in the background."
      confirmLabel="Start run"
      confirmDisabled={params === null || notReady !== null}
      onConfirm={submit}
      onCancel={onClose}
    >
      <SelectField
        label="Questionnaire"
        placeholder="Choose a questionnaire"
        value={questionnaire ? questionnaireId : ""}
        onChange={change(setQuestionnaireId)}
        options={optionsOf(questionnaires, questionnaireKey, describeQuestionnaire)}
      />
      <SelectField
        label="Dataset"
        placeholder="Choose a dataset"
        value={dataset ? datasetId : ""}
        onChange={change(chooseDataset)}
        options={optionsOf(
          datasets,
          datasetKey,
          ({ name, report }) => `${name} · ${formatCount(report.posts_kept)} posts`,
        )}
      />
      {dataset && <RunScopeSection dataset={dataset} value={scope} onChange={change(setScope)} />}
      <ModelField
        models={models}
        model={model}
        onChange={change(setChosenModel)}
        usage={
          estimate && authors !== undefined
            ? { requests: authors, tokens: estimate.inputTokens + estimate.outputTokens }
            : undefined
        }
      />
      {model && settings && (
        <ModelSettingsFields
          model={model}
          settings={settings}
          textLimits={limits.text_limits}
          onReasoningChange={change(setChosenLevel)}
          onTextChange={change(setChosenText)}
        />
      )}
      <TextInputField
        label="Posts per author"
        type="number"
        helperText="Each author's latest posts among those chosen above are sent to the LLM, as many as fit in its text limit."
        error={
          postsPerAuthor !== "" && !postsAreValid
            ? `Enter a whole number from 1 to ${maxPosts}.`
            : undefined
        }
        value={postsPerAuthor}
        onChange={change(setPostsPerAuthor)}
      />
      <TextInputField
        label="Minimum words per author"
        type="number"
        helperText="Counted together in the author's posts that are sent to the LLM, without links and mentions. Authors with fewer words get no score. With little text, such as under 100 words, scores are less reliable."
        error={
          minWords !== "" && !wordsAreValid
            ? `Enter a whole number from 1 to ${formatCount(maxWords)}.`
            : undefined
        }
        value={minWords}
        onChange={change(setMinWords)}
      />
      <Box
        component="section"
        aria-label="Summary"
        sx={{ display: "flex", flexDirection: "column", gap: tokens.space.md }}
      >
        <Typography variant="label" component="h3">
          Summary
        </Typography>
        <KeyValueList items={summary} />
        <Typography variant="small" sx={{ color: "text.secondary" }}>
          Words and tokens are a rough estimate that assumes {WORDS_PER_POST} words per post.
          Authors below the minimum are included in these numbers, but are not sent to the LLM. The
          run saves its questionnaire version, prompt, model and parameters, so the scores can be
          reproduced.
        </Typography>
        {mayReason && (
          <Typography variant="small" sx={{ color: "text.secondary" }}>
            {hasLevels ? "Reasoning tokens" : "This model may also reason. Those tokens"} come on
            top of the tokens out, and how many is not known in advance.
            {settings?.reasoning &&
              ` The reasoning and the answer together are limited to ${formatCount(settings.reasoning.max_reply_tokens)} tokens per request.`}
          </Typography>
        )}
      </Box>
      {/* The chosen model's own reason, above, already says the same. */}
      {notReady && model?.unavailable_code !== "not_ready" && <NotReadyCallout reason={notReady} />}
      {error && <Callout tone="warning">{error}</Callout>}
      {confirming && (
        <SendPostsDialog
          model={confirming.model}
          authors={confirming.authors}
          onConfirm={() => startRun(confirming.params)}
          onCancel={() => setConfirming(undefined)}
        />
      )}
    </FormDialog>
  );
}
