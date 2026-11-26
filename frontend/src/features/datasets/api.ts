export type DatasetStatus = "uploading" | "ready" | "failed";

export type Dataset = {
  id: string;
  name: string;
  /** null until ingestion has counted them. */
  authorCount: number | null;
  postCount: number | null;
  /** Calendar date, YYYY-MM-DD, with no time (shown as that day in every timezone). */
  uploadedAt: string;
  status: DatasetStatus;
  /** Rows dropped during ingestion; shown next to "Ready" when above zero. */
  skippedRows: number;
};

// Mock in the shape of the planned GET /datasets, until that endpoint exists.
const MOCK_DATASETS: Dataset[] = [
  {
    id: "1",
    name: "pandora_v1",
    authorCount: 10288,
    postCount: 3104552,
    uploadedAt: "2026-11-12",
    status: "ready",
    skippedRows: 0,
  },
  {
    id: "2",
    name: "twitter_mh",
    authorCount: 4120,
    postCount: 2410907,
    uploadedAt: "2026-11-03",
    status: "ready",
    skippedRows: 37,
  },
  {
    id: "3",
    name: "reddit_sample",
    authorCount: null,
    postCount: null,
    uploadedAt: "2026-11-14",
    status: "uploading",
    skippedRows: 0,
  },
];

export async function listDatasets(): Promise<Dataset[]> {
  return MOCK_DATASETS;
}
