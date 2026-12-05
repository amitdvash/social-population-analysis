import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";
import { Link } from "react-router";

import {
  DataTable,
  EmptyState,
  PageHeader,
  SectionCard,
  SelectField,
  StatCard,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { getTopics, listTopicDatasets, type Topic, type TopicResults } from "../api";
import { TopicMap } from "../components/TopicMap";

// The filter dropdowns' width in the Figma screen.
const FILTER_WIDTH = 320;
// The table lists the largest topics; the map shows a few more.
const TABLE_TOPICS = 6;

function topicColumns(populations: string[]): GridColDef<Topic>[] {
  return [
    { field: "id", headerName: "#", width: 56 },
    { field: "keywords", headerName: "Topic", flex: 1, minWidth: 200 },
    {
      field: "posts",
      headerName: "Posts",
      width: 96,
      align: "right",
      headerAlign: "right",
      valueFormatter: formatCount,
    },
    ...populations.map((population, index): GridColDef<Topic> => ({
      field: population,
      headerName: population,
      width: 96,
      align: "right",
      headerAlign: "right",
      valueGetter: (_value, row) => row.shares[index],
      renderCell: ({ row }) => (
        // Bold marks the population that writes more about the topic.
        <Typography
          variant={row.shares[index] === Math.max(...row.shares) ? "bodyStrong" : "body"}
          component="span"
        >
          {row.shares[index].toFixed(1)}%
        </Typography>
      ),
    })),
  ];
}

function Results({ results }: { results: TopicResults }) {
  const inTopics = (results.posts_in_topics / results.posts_total) * 100;
  return (
    <>
      <Box sx={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: tokens.space.md }}>
        <StatCard
          label="Topics found"
          value={results.topics_found}
          caption={`Minimum topic size: ${results.min_topic_size} posts`}
        />
        <StatCard
          label="Posts in topics"
          value={results.posts_in_topics}
          caption={`${inTopics.toFixed(1)}% · the rest are outliers`}
        />
        <StatCard label="Model" value={results.model} caption={results.model_note} />
      </Box>
      <Box sx={{ display: "grid", gridTemplateColumns: "2fr 3fr", gap: tokens.space.md }}>
        <SectionCard
          title="Topic map"
          description="Each circle is a topic. Size is the number of posts; close circles are similar topics."
        >
          <TopicMap topics={results.topics} highlighted={TABLE_TOPICS} />
        </SectionCard>
        <SectionCard
          title="Topics"
          description={`Share of each population's posts that belong to the topic. Top ${TABLE_TOPICS} of ${results.topics_found}.`}
        >
          <DataTable
            rows={results.topics.slice(0, TABLE_TOPICS)}
            columns={topicColumns(results.populations)}
            hideFooter
          />
          <Typography variant="small" sx={{ color: "text.secondary" }}>
            Bold marks the population that writes more about the topic.
          </Typography>
        </SectionCard>
      </Box>
    </>
  );
}

/** The topics BERTopic found in a dataset, and how much each population writes about them. */
export function TopicsPage() {
  const projectId = useProjectId();
  const datasets = useLoad(() => listTopicDatasets(projectId), String(projectId));
  const [chosenId, setChosenId] = useState<number | null>(null);

  const datasetList = datasets.load.state === "done" ? datasets.load.data : [];
  const dataset = datasetList.find((candidate) => candidate.id === chosenId) ?? datasetList[0];
  const results = useLoad(
    () => (dataset ? getTopics(projectId, dataset.id) : Promise.resolve(null)),
    `${projectId}:${dataset?.id}`,
  );

  const runButton = (
    <Button variant="contained" component={Link} to="new">
      Run topic modeling
    </Button>
  );

  return (
    <>
      <PageHeader
        title="Topics"
        description="Topics found with BERTopic, and how much each population writes about them."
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
              description="Upload a dataset to this project, then run topic modeling on it."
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
                errorMessage="The topics didn't load."
              >
                {(data) =>
                  data ? (
                    <Results results={data} />
                  ) : (
                    <EmptyState
                      title="No topics for this dataset yet"
                      description="Run topic modeling to find the topics in its posts. It runs in the background on the server."
                      action={runButton}
                    />
                  )
                }
              </Loaded>
            </>
          )
        }
      </Loaded>
    </>
  );
}
