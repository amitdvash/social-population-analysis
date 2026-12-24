import type { GridColDef } from "@mui/x-data-grid";
import { useMemo, useState } from "react";

import { DATA_TABLE_PAGE_SIZE, DataTable, SectionCard, StrongCell } from "../../../design-system";
import { formatCount } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { NO_POPULATION } from "../../../shared/populations";
import { useLoad } from "../../../shared/useLoad";
import { getAuthorScores, type AuthorScoresPage } from "../api";
import { POLARITY_KEY, scoreLabel } from "../scores";
import { DownloadResults } from "./DownloadResults";

type AuthorScores = AuthorScoresPage["items"][number];

const twoDecimals = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
// Polarity runs from -1 to 1, so a positive one says so.
const signedTwoDecimals = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: "exceptZero",
});

function columnsFor(keys: string[], hasPopulations: boolean): GridColDef<AuthorScores>[] {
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
      // Eight or more score columns would otherwise squeeze this one to nothing.
      minWidth: 140,
      renderCell: ({ value }) => <StrongCell>{value}</StrongCell>,
    },
    // Without populations every row would say the same, while the charts say "All authors".
    ...(hasPopulations ? [population] : []),
    {
      field: "post_count",
      headerName: "Posts",
      width: 90,
      align: "right",
      headerAlign: "right",
      valueFormatter: (count: number) => formatCount(count),
    },
    ...keys.map((key): GridColDef<AuthorScores> => ({
      field: key,
      headerName: scoreLabel(key),
      width: 110,
      align: "right",
      headerAlign: "right",
      valueGetter: (_value, author) => author.scores[key],
      valueFormatter: (score: number) =>
        (key === POLARITY_KEY ? signedTwoDecimals : twoDecimals).format(score),
    })),
  ];
}

type AuthorsAndDownloadsProps = {
  projectId: number;
  runId: number;
  /** The score columns to show, in order. */
  keys: string[];
  /** Every score the run has, which are columns of its downloads. */
  scoreKeys: string[];
  postCount: number;
  populationCount: number;
  hasPopulations: boolean;
};

/** One run's authors, 25 to a page, and the links to download its scores. */
export function AuthorsAndDownloads({
  projectId,
  runId,
  keys,
  scoreKeys,
  postCount,
  populationCount,
  hasPopulations,
}: AuthorsAndDownloadsProps) {
  const [page, setPage] = useState(0);
  const { load, retry } = useLoad(["emotionAuthors", projectId, runId, page], () =>
    getAuthorScores(projectId, runId, page + 1, DATA_TABLE_PAGE_SIZE),
  );
  // The page on screen stays until the next one arrives, instead of a loading state.
  const [shown, setShown] = useState<AuthorScoresPage | null>(null);
  if (load.state === "done" && load.data !== shown) setShown(load.data);
  const columns = useMemo(() => columnsFor(keys, hasPopulations), [keys, hasPopulations]);

  return (
    <>
      <SectionCard
        title="Authors"
        description="Each author's mean scores over their posts, by population and then author."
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
      {shown !== null && (
        <DownloadResults
          projectId={projectId}
          runId={runId}
          rows={{ posts: postCount, authors: shown.total, populations: populationCount }}
          scoreKeys={scoreKeys}
        />
      )}
    </>
  );
}
