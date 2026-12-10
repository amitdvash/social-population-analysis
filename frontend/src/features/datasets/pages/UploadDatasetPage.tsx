import { useState } from "react";
import { useNavigate } from "react-router";

import { ApiError } from "../../../api/client";
import { FormWizard, PageHeader } from "../../../design-system";
import { uploadDataset, type IngestionReport } from "../api";
import {
  AUTHOR_FIELDS,
  guessDraft,
  isDraftComplete,
  POST_FIELDS,
  toColumnMapping,
  type AuthorsDraft,
  type PostsDraft,
} from "../columnMapping";
import { ChooseFilesStep, type ChosenCsv } from "../components/ChooseFilesStep";
import { IngestionReportStep } from "../components/IngestionReportStep";
import { MapColumnsStep } from "../components/MapColumnsStep";
import { readCsvHeader } from "../csvHeader";
import { useProjectId } from "../../../shared/useProjectId";

const DATASET_NAME = /^[A-Za-z0-9_]+$/;
const NO_HEADER =
  "This file has no header row. Put the column names in the first row and choose it again.";
const UNREADABLE = "This file couldn't be read. Check that it's a CSV and choose it again.";

type ReadyCsv = { file: File; columns: string[] };

// The upload's own errors, whose API message says what to change; any other failure keeps
// the wizard's generic message and Try again.
const FIXABLE_UPLOAD_ERRORS = [
  "dataset_name_taken",
  "file_too_large",
  "unknown_column",
  "too_many_populations",
  "unreadable_csv",
  "no_posts_kept",
];
// nginx refuses a request over 10 GB with its own 413 page, before the API sees it.
const FILES_TOO_LARGE_TOGETHER = "The two files together are larger than 10 GB.";

function describeUploadError(error: unknown): string | undefined {
  if (!(error instanceof ApiError)) return undefined;
  if (error.status === 413 && error.code === "http_error") {
    return `${FILES_TOO_LARGE_TOGETHER} Nothing was saved.`;
  }
  if (!FIXABLE_UPLOAD_ERRORS.includes(error.code)) return undefined;
  return `${error.message} Nothing was saved.`;
}

function isReady(csv: ChosenCsv | null): csv is ReadyCsv & ChosenCsv {
  return csv !== null && csv.columns !== null && csv.columns.length > 0 && !csv.error;
}

/**
 * Chooses a CSV and reads its header. Returns the chosen file, a handler for a new one, and
 * the mapping draft, which restarts from the new header each time.
 */
function useCsvWithDraft<Draft>(guess: (columns: string[]) => Draft) {
  const [state, setState] = useState<{ csv: ChosenCsv | null; draft: Draft | null }>({
    csv: null,
    draft: null,
  });

  async function choose(file: File) {
    setState({ csv: { file, columns: null }, draft: null });
    let read: { csv: ChosenCsv; draft: Draft | null };
    try {
      const columns = await readCsvHeader(file);
      read =
        columns.length === 0
          ? { csv: { file, columns, error: NO_HEADER }, draft: null }
          : { csv: { file, columns }, draft: guess(columns) };
    } catch {
      read = { csv: { file, columns: [], error: UNREADABLE }, draft: null };
    }
    // A file chosen while this one was being read replaces it.
    setState((current) => (current.csv?.file === file ? read : current));
  }

  const setDraft = (draft: Draft) => setState((current) => ({ ...current, draft }));

  return { csv: state.csv, choose, draft: state.draft, setDraft };
}

/** Datasets › Upload: name and files, column mapping, then the ingestion report. */
export function UploadDatasetPage() {
  const navigate = useNavigate();
  const projectId = useProjectId();
  const [name, setName] = useState("");
  const authors = useCsvWithDraft<AuthorsDraft>((columns) => guessDraft(AUTHOR_FIELDS, columns));
  const posts = useCsvWithDraft<PostsDraft>((columns) => guessDraft(POST_FIELDS, columns));
  const [report, setReport] = useState<IngestionReport | null>(null);

  const trimmedName = name.trim();
  const nameError =
    trimmedName !== "" && !DATASET_NAME.test(trimmedName)
      ? "Use only letters, numbers and underscores."
      : undefined;
  const authorsCsv = isReady(authors.csv) ? authors.csv : null;
  const postsCsv = isReady(posts.csv) ? posts.csv : null;
  const filesChosen = trimmedName !== "" && !nameError && authorsCsv !== null && postsCsv !== null;

  const mapping =
    authorsCsv && postsCsv && authors.draft && posts.draft
      ? { authorsCsv, postsCsv, authorsDraft: authors.draft, postsDraft: posts.draft }
      : null;
  const isMapped =
    mapping !== null &&
    isDraftComplete(AUTHOR_FIELDS, mapping.authorsDraft) &&
    isDraftComplete(POST_FIELDS, mapping.postsDraft);

  async function upload() {
    if (!mapping) return;
    const dataset = await uploadDataset(projectId, {
      name: trimmedName,
      authorsFile: mapping.authorsCsv.file,
      postsFile: mapping.postsCsv.file,
      mapping: toColumnMapping(
        mapping.authorsCsv.columns,
        mapping.authorsDraft,
        mapping.postsCsv.columns,
        mapping.postsDraft,
      ),
    });
    setReport(dataset.report);
  }

  const backToDatasets = () => navigate(`/projects/${projectId}/datasets`);

  return (
    <>
      <PageHeader
        title="Upload dataset"
        description="Upload your authors and posts CSV files, map the columns, and review the result."
      />
      <FormWizard
        steps={[
          {
            label: "Choose files",
            isValid: filesChosen,
            content: (
              <ChooseFilesStep
                name={name}
                onNameChange={setName}
                nameError={nameError}
                authors={authors.csv}
                posts={posts.csv}
                onAuthorsFile={authors.choose}
                onPostsFile={posts.choose}
              />
            ),
          },
          {
            label: "Map columns",
            isValid: isMapped,
            submit: { label: "Upload dataset", run: upload },
            content: mapping && (
              <MapColumnsStep
                authors={{
                  fileName: mapping.authorsCsv.file.name,
                  columns: mapping.authorsCsv.columns,
                  draft: mapping.authorsDraft,
                  onChange: authors.setDraft,
                }}
                posts={{
                  fileName: mapping.postsCsv.file.name,
                  columns: mapping.postsCsv.columns,
                  draft: mapping.postsDraft,
                  onChange: posts.setDraft,
                }}
              />
            ),
          },
          {
            label: "Ingestion report",
            isValid: true,
            content: report && mapping && (
              <IngestionReportStep
                report={report}
                authorsFileName={mapping.authorsCsv.file.name}
                postsFileName={mapping.postsCsv.file.name}
              />
            ),
          },
        ]}
        onCancel={backToDatasets}
        onFinish={backToDatasets}
        finishLabel="Done"
        describeError={describeUploadError}
      />
    </>
  );
}
