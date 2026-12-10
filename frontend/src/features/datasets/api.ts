/** Why ingestion dropped a row; the backend's RejectionReason. */
export type RejectionReason =
  | "unknown_author"
  | "empty_text"
  | "invalid_timestamp"
  | "duplicate_id"
  | "missing_post_id"
  | "missing_author_id";

export type RejectedRows = Partial<Record<RejectionReason, number>>;

/** What ingestion did with the two files; the backend's IngestionReport. */
export type IngestionReport = {
  authors_read: number;
  authors_kept: number;
  posts_read: number;
  posts_kept: number;
  rejected_authors: RejectedRows;
  rejected_posts: RejectedRows;
  /** Kept authors per population value; null, like the next field, when no column was chosen. */
  population_counts: Record<string, number> | null;
  authors_without_population: number | null;
};

/** One dataset, as GET /api/datasets returns it (docs/requirements/datasets-upload.md). */
export type DatasetOut = {
  id: number;
  project_id: number;
  name: string;
  uploaded_by: { user_id: number; full_name: string };
  /** ISO 8601 date and time, with a timezone. */
  created_at: string;
  report: IngestionReport;
};

const MOCK_REPORT = {
  rejected_authors: {},
  rejected_posts: {},
  population_counts: null,
  authors_without_population: null,
};

// Mock of GET /api/datasets?project_id=, until the endpoint exists. The real one returns
// Page[DatasetOut]; paging comes with it.
const MOCK_DATASETS: DatasetOut[] = [
  {
    id: 1,
    project_id: 1,
    name: "pandora_v1",
    uploaded_by: { user_id: 1, full_name: "Omri" },
    created_at: "2026-11-12T09:15:00Z",
    report: {
      ...MOCK_REPORT,
      authors_read: 10310,
      authors_kept: 10288,
      posts_read: 3250018,
      posts_kept: 3104552,
    },
  },
  {
    id: 2,
    project_id: 1,
    name: "twitter_mh",
    uploaded_by: { user_id: 1, full_name: "Omri" },
    created_at: "2026-11-03T18:40:00Z",
    report: {
      ...MOCK_REPORT,
      authors_read: 4120,
      authors_kept: 4120,
      posts_read: 2410944,
      posts_kept: 2410907,
    },
  },
  {
    id: 3,
    project_id: 1,
    name: "reddit_sample",
    uploaded_by: { user_id: 2, full_name: "Dana" },
    created_at: "2026-11-14T07:05:00Z",
    report: {
      ...MOCK_REPORT,
      authors_read: 900,
      authors_kept: 900,
      posts_read: 52000,
      posts_kept: 52000,
    },
  },
];

export async function listDatasets(): Promise<DatasetOut[]> {
  return MOCK_DATASETS;
}

/** Which column of each file holds each field; the backend's ColumnMapping (datasets/types.py). */
export type ColumnMapping = {
  authors: {
    author_id: string;
    username: string | null;
    population: string | null;
    metadata_columns: string[];
  };
  posts: {
    post_id: string;
    author_id: string;
    text: string;
    created_at: string;
    lang: string | null;
    metadata_columns: string[];
  };
};

export type DatasetUpload = {
  name: string;
  authorsFile: File;
  postsFile: File;
  mapping: ColumnMapping;
};

// Mock of POST /api/projects/{project_id}/datasets, until the endpoint exists (#46). The
// real one sends the files and the mapping as multipart/form-data.
export async function uploadDataset(upload: DatasetUpload): Promise<DatasetOut> {
  return {
    id: MOCK_DATASETS.length + 1,
    project_id: 1,
    name: upload.name,
    uploaded_by: { user_id: 1, full_name: "Omri" },
    created_at: new Date().toISOString(),
    report: {
      authors_read: 10310,
      authors_kept: 10288,
      posts_read: 3250018,
      posts_kept: 3104552,
      rejected_authors: { duplicate_id: 12, missing_author_id: 10 },
      rejected_posts: {
        unknown_author: 1203,
        empty_text: 8914,
        invalid_timestamp: 37,
        duplicate_id: 2055,
        missing_post_id: 120004,
        missing_author_id: 13253,
      },
      ...(upload.mapping.authors.population
        ? {
            population_counts: { doctor: 6120, nurse: 3906 },
            authors_without_population: 262,
          }
        : { population_counts: null, authors_without_population: null }),
    },
  };
}
