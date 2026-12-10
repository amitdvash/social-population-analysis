import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import type { GridColDef } from "@mui/x-data-grid";
import { useState } from "react";
import { Link, useParams } from "react-router";

import {
  DataTable,
  KeyValueList,
  PageHeader,
  SectionCard,
  StatCard,
  StrongCell,
} from "../../../design-system";
import { tokens } from "../../../design-system/theme";
import { formatCount, formatDate } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { getQuestionnaireResults, type QuestionnaireResults } from "../api";
import { AnswersPerItemChart } from "../components/AnswersPerItemChart";
import { ScoreDistributionChart } from "../components/ScoreDistributionChart";

const TABS = ["Scores", "Per item", "Authors", "Run details"] as const;
type ResultsTab = (typeof TABS)[number];
// The Scores tab previews the first items; Per item shows them all.
const PREVIEW_ITEMS = 3;

type AuthorScore = QuestionnaireResults["authors"][number];

const authorColumns: GridColDef<AuthorScore>[] = [
  {
    field: "author_id",
    headerName: "Author",
    flex: 1,
    renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
  },
  { field: "population", headerName: "Population", width: 160 },
  { field: "score", headerName: "Score", width: 110 },
  { field: "band", headerName: "Severity", width: 160 },
];

/** One row per author, as the results table shows them. */
function toCsv(results: QuestionnaireResults): string {
  const rows = results.authors.map((author) =>
    [author.author_id, author.population, author.score, author.band].join(","),
  );
  return ["author_id,population,score,severity", ...rows].join("\n");
}

function downloadCsv(results: QuestionnaireResults) {
  const url = URL.createObjectURL(new Blob([toCsv(results)], { type: "text/csv" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `${results.questionnaire}_${results.dataset_name}_run${results.run_id}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

/** A questionnaire run's scores: per population, per item and per author. */
export function QuestionnaireResultsPage() {
  const projectId = useProjectId();
  const runId = Number(useParams().runId);
  const { load, retry } = useLoad(["questionnaireResults", projectId, runId], () =>
    getQuestionnaireResults(projectId, runId),
  );
  const [tab, setTab] = useState<ResultsTab>("Scores");

  return (
    <Loaded load={load} onRetry={retry} errorMessage="The results didn't load.">
      {(results) => {
        const title = `${results.questionnaire} · ${results.dataset_name}`;
        const populations = results.populations.map((population) => population.name);
        const answersChart = (items: QuestionnaireResults["items"]) => (
          <AnswersPerItemChart
            populations={populations}
            answerLabels={results.answer_labels}
            items={items}
          />
        );
        return (
          <>
            <PageHeader
              breadcrumbs={[
                { label: "Questionnaires", to: `/projects/${projectId}/questionnaires` },
                { label: title },
              ]}
              title={title}
              description={`Run #${results.run_id} · ${results.llm} model · prompt ${results.prompt_version} · finished ${formatDate(results.finished_at)}`}
              action={
                <Button variant="outlined" onClick={() => downloadCsv(results)}>
                  Export CSV
                </Button>
              }
            />
            <Box
              sx={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: tokens.space.md }}
            >
              <StatCard
                label="Authors scored"
                value={results.authors_scored}
                caption={`of ${formatCount(results.authors_total)} · ${results.not_enough_data} marked "not enough data"`}
              />
              {results.populations.map((population) => (
                <StatCard
                  key={population.name}
                  label={`${population.name} · mean score`}
                  value={population.mean_score.toFixed(1)}
                  caption={`${formatCount(population.authors)} authors · ${population.band}`}
                />
              ))}
            </Box>
            <Tabs value={tab} onChange={(_event, value: ResultsTab) => setTab(value)}>
              {TABS.map((label) => (
                <Tab key={label} label={label} value={label} />
              ))}
            </Tabs>
            {tab === "Scores" && (
              <>
                <SectionCard
                  title="Score distribution by population"
                  description={`Share of authors in each ${results.questionnaire} severity band.`}
                >
                  <ScoreDistributionChart populations={populations} bands={results.distribution} />
                </SectionCard>
                <SectionCard
                  title="Answers per item"
                  description={`How the LLM answered each item for the authors of each population. First ${Math.min(PREVIEW_ITEMS, results.items.length)} of ${results.items.length} items.`}
                >
                  {answersChart(results.items.slice(0, PREVIEW_ITEMS))}
                </SectionCard>
              </>
            )}
            {tab === "Per item" && (
              <SectionCard
                title="Answers per item"
                description="How the LLM answered each item for the authors of each population."
              >
                {answersChart(results.items)}
              </SectionCard>
            )}
            {tab === "Authors" && (
              <DataTable
                rows={results.authors}
                columns={authorColumns}
                getRowId={(row) => row.author_id}
              />
            )}
            {tab === "Run details" && (
              <SectionCard
                title="Parameters"
                description="Saved with the run so the scores can be reproduced."
              >
                <KeyValueList items={results.parameters} />
                <Box>
                  <Button
                    variant="outlined"
                    component={Link}
                    to={`/projects/${projectId}/runs/${results.run_id}`}
                  >
                    Open the run's log
                  </Button>
                </Box>
              </SectionCard>
            )}
          </>
        );
      }}
    </Loaded>
  );
}
