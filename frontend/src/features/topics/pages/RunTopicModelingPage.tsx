import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import {
  CheckboxField,
  KeyValueList,
  PageHeader,
  SectionCard,
  SelectField,
  TextInputField,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { useNotReadyReason } from "../../../shared/features";
import { formatCount } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { NotReadyCallout } from "../../../shared/NotReadyCallout";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { listTopicDatasets, startTopicRun } from "../api";

// The form column's width in the Figma screen.
const FORM_WIDTH = 560;
// Embedding throughput on the university server's GPU, from test runs.
const POSTS_PER_SECOND = 75;
const TOPIC_COUNTS = ["10", "20", "30", "50"];

const isWholeNumber = (value: string, min: number) =>
  Number.isInteger(Number(value)) && Number(value) >= min;

function formatHours(seconds: number): string {
  const hours = Math.round(seconds / 3600);
  if (hours < 1) return `About ${Math.max(1, Math.round(seconds / 60))} minutes`;
  return hours === 1 ? "About 1 hour" : `About ${hours} hours`;
}

/** Topics › New run: BERTopic's settings, with a summary of the run. */
export function RunTopicModelingPage() {
  const projectId = useProjectId();
  const navigate = useNavigate();
  const topicsPath = `/projects/${projectId}/topics`;
  const { load, retry } = useLoad(["topicDatasets", projectId], () => listTopicDatasets(projectId));
  const [datasetId, setDatasetId] = useState("");
  const [minTopicSize, setMinTopicSize] = useState("50");
  const [topicCount, setTopicCount] = useState("auto");
  const [seed, setSeed] = useState("42");
  const [removeStopWords, setRemoveStopWords] = useState(true);
  const [isStarting, setIsStarting] = useState(false);
  const notReady = useNotReadyReason("topics");

  const sizeError =
    minTopicSize !== "" && !isWholeNumber(minTopicSize, 2)
      ? "Enter a whole number of 2 or more."
      : undefined;
  const seedError = seed !== "" && !isWholeNumber(seed, 0) ? "Enter a whole number." : undefined;
  const canStart =
    datasetId !== "" && minTopicSize !== "" && seed !== "" && !sizeError && !seedError;

  async function start() {
    setIsStarting(true);
    try {
      await startTopicRun(projectId, {
        datasetId: Number(datasetId),
        minTopicSize: Number(minTopicSize),
        topicCount: topicCount === "auto" ? null : Number(topicCount),
        seed: Number(seed),
        removeStopWords,
      });
      navigate(`/projects/${projectId}/runs`);
    } finally {
      setIsStarting(false);
    }
  }

  return (
    <>
      <PageHeader
        breadcrumbs={[{ label: "Topics", to: topicsPath }, { label: "New run" }]}
        title="Run topic modeling"
        description="Finds the topics in all posts of a dataset with BERTopic. The model runs on the university server."
      />
      {notReady && (
        <Box sx={{ mb: tokens.space.md }}>
          <NotReadyCallout reason={notReady} />
        </Box>
      )}
      <Loaded load={load} onRetry={retry} errorMessage="The datasets didn't load.">
        {(datasets) => {
          const dataset = datasets.find((candidate) => String(candidate.id) === datasetId);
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
                  label="Dataset"
                  placeholder="Choose a dataset"
                  value={datasetId}
                  onChange={setDatasetId}
                  options={datasets.map((candidate) => ({
                    value: String(candidate.id),
                    label: `${candidate.name} · ${formatCount(candidate.posts)} posts`,
                  }))}
                />
                <TextInputField
                  label="Minimum topic size"
                  type="number"
                  helperText="Smaller topics are merged into others or marked as outliers."
                  error={sizeError}
                  value={minTopicSize}
                  onChange={setMinTopicSize}
                />
                <SelectField
                  label="Number of topics"
                  helperText="Or set a number to merge similar topics after the run."
                  value={topicCount}
                  onChange={setTopicCount}
                  options={[
                    { value: "auto", label: "Automatic" },
                    ...TOPIC_COUNTS.map((count) => ({ value: count, label: count })),
                  ]}
                />
                <TextInputField
                  label="Random seed"
                  type="number"
                  helperText="Same seed and same data give the same topics."
                  error={seedError}
                  value={seed}
                  onChange={setSeed}
                />
                <CheckboxField
                  label="Remove English stop words from topic keywords"
                  checked={removeStopWords}
                  onChange={setRemoveStopWords}
                />
                <Box sx={{ display: "flex", justifyContent: "flex-end", gap: tokens.space.sm }}>
                  <Button variant="outlined" component={Link} to={topicsPath}>
                    Cancel
                  </Button>
                  <Button
                    variant="contained"
                    disabled={!canStart || isStarting || notReady !== null}
                    onClick={start}
                  >
                    Start run
                  </Button>
                </Box>
              </Box>
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <SectionCard title="Summary">
                  <KeyValueList
                    items={[
                      { label: "Posts", value: dataset ? formatCount(dataset.posts) : "—" },
                      { label: "Embeddings", value: "Computed in batches, saved as they finish" },
                      {
                        label: "Estimated time",
                        value: dataset ? formatHours(dataset.posts / POSTS_PER_SECOND) : "—",
                      },
                      { label: "Cost", value: "Free · runs on the server" },
                    ]}
                  />
                  <Typography variant="small" sx={{ color: "text.secondary" }}>
                    Clustering runs once on all posts at the end, so the topics are found across the
                    whole dataset.
                  </Typography>
                </SectionCard>
              </Box>
            </Box>
          );
        }}
      </Loaded>
    </>
  );
}
