import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import { useState } from "react";
import { Link } from "react-router";

import { Callout, EmptyState, PageHeader } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { AnalysisRunsTable } from "../../../shared/AnalysisRunsTable";
import { useNotReadyReason } from "../../../shared/features";
import { Loaded } from "../../../shared/Loaded";
import { NotReadyCallout } from "../../../shared/NotReadyCallout";
import { isActive, REFRESH_MS } from "../../../shared/runs";
import { datasetLabel, describeRunChoice } from "../../../shared/runScope";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { listQuestionnaireRuns, loadRunChoices, type ListedQuestionnaireRun } from "../api";
import { RunQuestionnaireDialog } from "../components/RunQuestionnaireDialog";
import { describeRunModel } from "../runModel";

/** The project's questionnaire runs; a finished one opens its scores, any other its progress. */
export function QuestionnaireRunsPage() {
  const projectId = useProjectId();
  const runs = useLoad(["questionnaireRuns", projectId], () => listQuestionnaireRuns(projectId), {
    refreshAfter: (loaded) => (loaded.some(isActive) ? REFRESH_MS : false),
  });
  const choices = useLoad(["questionnaireRunChoices", projectId], () => loadRunChoices(projectId), {
    refreshAfter: ({ models }) =>
      models.some((model) => model.unavailable_code === "not_ready") ? REFRESH_MS : false,
  });
  const loadedChoices = choices.load.state === "done" ? choices.load.data : null;
  const [isRunDialogOpen, setIsRunDialogOpen] = useState(false);
  const notReady = useNotReadyReason("questionnaires");

  const datasetOf = ({ params }: ListedQuestionnaireRun) =>
    loadedChoices?.datasets.find((candidate) => candidate.id === params.dataset_id);
  // A run keeps only ids, and what they point to may be gone by now.
  function runName(run: ListedQuestionnaireRun): string[] {
    if (!loadedChoices) return [run.title];
    const { questionnaire_id: id, dataset_id: datasetId } = run.params;
    const questionnaire = loadedChoices.questionnaires.find(
      (candidate) => candidate.questionnaire_id === id,
    );
    return [questionnaire?.title ?? id, datasetLabel(datasetOf(run), datasetId)];
  }
  function runScope(run: ListedQuestionnaireRun): string {
    const choice = describeRunChoice(run.params, datasetOf(run)?.report.population_counts !== null);
    const { posts_per_author: posts } = run.params;
    return `${choice} · up to ${posts} ${posts === 1 ? "post" : "posts"} per author`;
  }

  // Disabled until the choices load, while the project has no dataset to run on, and while the
  // feature is not ready (e.g. its model is still downloading).
  const runButton = (
    <Button
      variant="contained"
      disabled={!loadedChoices || loadedChoices.datasets.length === 0 || notReady !== null}
      onClick={() => setIsRunDialogOpen(true)}
    >
      Run questionnaire
    </Button>
  );

  return (
    <>
      <PageHeader
        title="Questionnaires"
        description="Questionnaire runs on this project's datasets. Open a finished run to see its scores."
        action={
          <Box sx={{ display: "flex", flexWrap: "wrap", gap: tokens.space.sm }}>
            <Button variant="outlined" component={Link} to="library">
              Questionnaire library
            </Button>
            {runButton}
          </Box>
        }
      />
      <Callout>
        Scores are research estimates of traits in the authors&apos; posts, never a diagnosis.
      </Callout>
      {notReady && <NotReadyCallout reason={notReady} />}
      <Loaded
        load={runs.load}
        onRetry={runs.retry}
        errorMessage="The questionnaire runs didn't load."
      >
        {(loadedRuns) =>
          loadedRuns.length === 0 ? (
            <Loaded
              load={choices.load}
              onRetry={choices.retry}
              errorMessage="The questionnaires and datasets didn't load."
            >
              {({ datasets }) =>
                datasets.length === 0 ? (
                  <EmptyState
                    title="No datasets yet"
                    description="Upload a dataset to this project, then run a questionnaire on it."
                    action={
                      <Button
                        variant="contained"
                        component={Link}
                        to={`/projects/${projectId}/datasets/upload`}
                      >
                        Upload dataset
                      </Button>
                    }
                  />
                ) : (
                  <EmptyState
                    title="No questionnaire runs yet"
                    description="Run a questionnaire on one of this project's datasets. It runs in the background on the server."
                    action={runButton}
                  />
                )
              }
            </Loaded>
          ) : (
            <AnalysisRunsTable
              projectId={projectId}
              feature="questionnaires"
              runs={loadedRuns}
              nameHeader="Questionnaire and scope"
              nameOf={runName}
              scopeOf={runScope}
              detailOf={({ params }) => describeRunModel(params, loadedChoices?.models ?? [])}
              maxPostsPerAuthor={({ params }) => params.posts_per_author}
              datasetOf={datasetOf}
              searchPlaceholder="Run number, questionnaire or dataset"
              searchAdvice="Search by run number, like 12 or #12, or by part of a questionnaire's or dataset's name."
              warning={
                choices.load.state === "error" && (
                  <Callout tone="warning">
                    The questionnaires and datasets didn&apos;t load, so the runs may show no author
                    counts or model names.{" "}
                    <Button variant="text" onClick={choices.retry}>
                      Try again
                    </Button>
                  </Callout>
                )
              }
            />
          )
        }
      </Loaded>
      {isRunDialogOpen && loadedChoices && (
        <RunQuestionnaireDialog
          projectId={projectId}
          choices={loadedChoices}
          onClose={() => setIsRunDialogOpen(false)}
        />
      )}
    </>
  );
}
