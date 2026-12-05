import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";
import { useNavigate } from "react-router";

import {
  Callout,
  DataTable,
  EmptyState,
  FormDialog,
  PageHeader,
  SectionCard,
  SelectField,
  StatCard,
  StrongCell,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import {
  EMOTION_MODELS,
  getEmotions,
  listEmotionDatasets,
  startEmotionRun,
  type EmotionDataset,
  type EmotionResults,
} from "../api";
import { EmotionsByPopulationChart } from "../components/EmotionsByPopulationChart";

// The filter dropdowns' width in the Figma screen.
const FILTER_WIDTH = 320;

type AuthorScores = EmotionResults["authors_scores"][number];

const authorColumns: GridColDef<AuthorScores>[] = [
  {
    field: "author_id",
    headerName: "Author",
    flex: 1,
    renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
  },
  { field: "population", headerName: "Population", width: 110 },
  {
    field: "fear",
    headerName: "Fear",
    width: 80,
    align: "right",
    headerAlign: "right",
    valueFormatter: (value: number) => value.toFixed(2),
  },
  {
    field: "sadness",
    headerName: "Sadness",
    width: 90,
    align: "right",
    headerAlign: "right",
    valueFormatter: (value: number) => value.toFixed(2),
  },
];

function Results({ results }: { results: EmotionResults }) {
  return (
    <>
      <Box sx={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: tokens.space.md }}>
        <StatCard label="Posts analysed" value={results.posts_analysed} />
        <StatCard label="Authors" value={results.authors} caption={results.authors_note} />
        <StatCard label="Model" value={results.model} caption={results.model_note} />
      </Box>
      <Box sx={{ display: "grid", gridTemplateColumns: "3fr 2fr", gap: tokens.space.md }}>
        <SectionCard
          title="Emotions by population"
          description={`Average share of each emotion in an author's posts. Top ${results.emotions.length} emotions.`}
        >
          <EmotionsByPopulationChart
            populations={results.populations}
            emotions={results.emotions}
          />
        </SectionCard>
        <SectionCard title="Authors" description="Emotion scores of each author. Sorted by fear.">
          <DataTable
            rows={[...results.authors_scores].sort((first, second) => second.fear - first.fear)}
            columns={authorColumns}
            getRowId={(row) => row.author_id}
            hideFooter
          />
        </SectionCard>
      </Box>
    </>
  );
}

/** Emotion scores per author and per population, for one dataset at a time. */
export function EmotionsPage() {
  const projectId = useProjectId();
  const navigate = useNavigate();
  const datasets = useLoad(() => listEmotionDatasets(projectId), String(projectId));
  const [chosenId, setChosenId] = useState<number | null>(null);
  const [isRunDialogOpen, setIsRunDialogOpen] = useState(false);
  const [runDatasetId, setRunDatasetId] = useState("");
  const [modelId, setModelId] = useState(EMOTION_MODELS[0].id);

  const datasetList: EmotionDataset[] = datasets.load.state === "done" ? datasets.load.data : [];
  const dataset = datasetList.find((candidate) => candidate.id === chosenId) ?? datasetList[0];
  const results = useLoad(
    () => (dataset ? getEmotions(projectId, dataset.id) : Promise.resolve(null)),
    `${projectId}:${dataset?.id}`,
  );

  function openRunDialog() {
    setRunDatasetId(dataset ? String(dataset.id) : "");
    setIsRunDialogOpen(true);
  }

  async function startRun() {
    await startEmotionRun(projectId, Number(runDatasetId), modelId);
    navigate(`/projects/${projectId}/runs`);
  }

  const runButton = (
    <Button variant="contained" onClick={openRunDialog}>
      Run emotion analysis
    </Button>
  );

  return (
    <>
      <PageHeader
        title="Emotions"
        description="Emotion scores per author and per population, from a GoEmotions model."
        action={runButton}
      />
      <Loaded
        load={datasets.load}
        onRetry={datasets.retry}
        errorMessage="The datasets didn't load."
      >
        {() =>
          !dataset ? (
            <EmptyState
              title="No datasets yet"
              description="Upload a dataset to this project, then run emotion analysis on it."
            />
          ) : (
            <>
              <Box sx={{ display: "flex", gap: tokens.space.md }}>
                <Box sx={{ width: FILTER_WIDTH }}>
                  <SelectField
                    label="Dataset"
                    value={String(dataset.id)}
                    onChange={(value) => setChosenId(Number(value))}
                    options={datasetList.map((candidate) => ({
                      value: String(candidate.id),
                      label: candidate.name,
                    }))}
                  />
                </Box>
                <Box sx={{ width: FILTER_WIDTH }}>
                  <SelectField
                    label="Compare"
                    value={dataset.comparisons[0] ?? "all"}
                    onChange={() => undefined}
                    disabled={dataset.comparisons.length < 2}
                    options={
                      dataset.comparisons.length > 0
                        ? dataset.comparisons.map((comparison) => ({
                            value: comparison,
                            label: comparison,
                          }))
                        : [{ value: "all", label: "All authors" }]
                    }
                  />
                </Box>
              </Box>
              <Loaded
                load={results.load}
                onRetry={results.retry}
                errorMessage="The emotion scores didn't load."
              >
                {(data) =>
                  data ? (
                    <Results results={data} />
                  ) : (
                    <EmptyState
                      title="No emotion scores for this dataset yet"
                      description="Run emotion analysis to score its posts. It runs in the background on the server."
                      action={runButton}
                    />
                  )
                }
              </Loaded>
            </>
          )
        }
      </Loaded>
      <FormDialog
        open={isRunDialogOpen}
        title="Run emotion analysis"
        description="Scores every post with the emotion model, then averages the scores per author and per population."
        confirmLabel="Start run"
        confirmDisabled={runDatasetId === ""}
        onConfirm={startRun}
        onCancel={() => setIsRunDialogOpen(false)}
      >
        <SelectField
          label="Dataset"
          placeholder="Choose a dataset"
          value={runDatasetId}
          onChange={setRunDatasetId}
          options={datasetList.map((candidate) => ({
            value: String(candidate.id),
            label: `${candidate.name} · ${formatCount(candidate.posts)} posts`,
          }))}
        />
        <SelectField
          label="Model"
          value={modelId}
          onChange={setModelId}
          options={EMOTION_MODELS.map((model) => ({ value: model.id, label: model.label }))}
        />
        <Callout tone="success">
          Runs on the university server. Posts do not leave the server, and there is no cost.
        </Callout>
      </FormDialog>
    </>
  );
}
