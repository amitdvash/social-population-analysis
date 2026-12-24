import type { GridColDef } from "@mui/x-data-grid";
import { useMemo, useState } from "react";

import { DATA_TABLE_PAGE_SIZE, DataTable, SectionCard, StrongCell } from "../../../design-system";
import { DownloadFile } from "../../../shared/DownloadFile";
import { fitsRowsAndCells } from "../../../shared/excel";
import { Loaded } from "../../../shared/Loaded";
import { NO_POPULATION } from "../../../shared/populations";
import { useLoad } from "../../../shared/useLoad";
import { getAuthorScores, scoresDownloadUrl, type AuthorScoresPage } from "../api";
import { capitalize, formatScore } from "../scores";

type AuthorScores = AuthorScoresPage["items"][number];

const OUTCOME_LABELS: Record<AuthorScores["outcome"], string> = {
  scored: "Scored",
  insufficient_evidence: "Not enough evidence",
  not_enough_data: "Too little text",
  invalid_response: "No valid answer",
  posts_too_long: "Posts too long",
  timed_out: "Model too slow",
};

// The file's columns before its traits: author_id, population and outcome.
const IDENTIFYING_COLUMNS = 3;

function columnsFor(traits: string[], hasPopulations: boolean): GridColDef<AuthorScores>[] {
  const population: GridColDef<AuthorScores> = {
    field: "population",
    headerName: "Population",
    width: 140,
    valueGetter: (population: string | null) => population ?? NO_POPULATION,
  };
  return [
    {
      field: "author_id",
      headerName: "Author",
      flex: 1,
      // The trait columns would otherwise squeeze this one to nothing.
      minWidth: 140,
      renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
    },
    // Without populations every row would say the same, while the charts say "All authors".
    ...(hasPopulations ? [population] : []),
    {
      field: "outcome",
      headerName: "Result",
      width: 180,
      valueFormatter: (outcome: AuthorScores["outcome"]) => OUTCOME_LABELS[outcome],
    },
    ...traits.map((trait): GridColDef<AuthorScores> => ({
      field: trait,
      headerName: capitalize(trait),
      width: 180,
      align: "right",
      headerAlign: "right",
      valueGetter: (_value, author) => author.scores[trait],
      valueFormatter: formatScore,
    })),
  ];
}

type AuthorsTableProps = {
  projectId: number;
  runId: number;
  traits: string[];
  authorCount: number;
  hasPopulations: boolean;
};

/** Each author's population and trait scores, a page at a time, and the links to download them. */
export function AuthorsTable({
  projectId,
  runId,
  traits,
  authorCount,
  hasPopulations,
}: AuthorsTableProps) {
  const [page, setPage] = useState(0);
  const { load, retry } = useLoad(["questionnaireAuthors", projectId, runId, page], () =>
    getAuthorScores(projectId, runId, page + 1, DATA_TABLE_PAGE_SIZE),
  );
  // The page on screen stays until the next one arrives, instead of a loading state.
  const [shown, setShown] = useState<AuthorScoresPage | null>(null);
  if (load.state === "done" && load.data !== shown) setShown(load.data);
  const columns = useMemo(() => columnsFor(traits, hasPopulations), [traits, hasPopulations]);

  return (
    <>
      <SectionCard
        title="Authors"
        description="Each author's score per trait. A dash means there is no score."
      >
        {shown === null || load.state === "error" ? (
          <Loaded load={load} onRetry={retry} errorMessage="The authors didn't load.">
            {() => null}
          </Loaded>
        ) : (
          <DataTable
            rows={shown.items}
            columns={columns}
            getRowId={(author) => author.author_id}
            serverPagination={{
              rowCount: shown.total,
              page,
              onPageChange: setPage,
              loading: load.state === "loading",
            }}
          />
        )}
      </SectionCard>
      <SectionCard title="Download results">
        <DownloadFile
          title="Authors"
          description="Each author's population, result and scores per trait"
          name="authors"
          csvUrl={scoresDownloadUrl(projectId, runId, "csv")}
          excelUrl={scoresDownloadUrl(projectId, runId, "xlsx")}
          fitsInExcel={fitsRowsAndCells(authorCount, IDENTIFYING_COLUMNS + traits.length)}
        />
      </SectionCard>
    </>
  );
}
