import { useParams } from "react-router";

import { EmptyState, PageHeader } from "../../../design-system";
import { formatDate } from "../../../shared/format";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { listDatasets } from "../api";
import { DatasetStatistics } from "../components/DatasetStatistics";

/** One dataset before any analysis: its size, its dates and how its posts spread (FR-5). */
export function DatasetPage() {
  const projectId = useProjectId();
  const datasetId = Number(useParams().datasetId);
  // The list shares its key with the Datasets page, so opening a row needs no new request.
  const { load: datasetsLoad, retry: retryDatasets } = useLoad(["datasets", projectId], () =>
    listDatasets(projectId),
  );

  return (
    <Loaded load={datasetsLoad} onRetry={retryDatasets} errorMessage="The dataset didn't load.">
      {(datasets) => {
        const dataset = datasets.find((candidate) => candidate.id === datasetId);
        const breadcrumbs = [
          { label: "Datasets", to: `/projects/${projectId}/datasets` },
          { label: dataset?.name ?? "Not found" },
        ];
        if (!dataset) {
          return (
            <>
              <PageHeader breadcrumbs={breadcrumbs} title="Dataset not found" />
              <EmptyState
                title="This dataset isn't in this project"
                description="It may have been deleted. Open one from the Datasets list."
              />
            </>
          );
        }
        return (
          <>
            <PageHeader
              breadcrumbs={breadcrumbs}
              title={dataset.name}
              description={`Uploaded ${formatDate(dataset.created_at)} by ${dataset.uploaded_by.full_name}`}
            />
            <DatasetStatistics dataset={dataset} />
          </>
        );
      }}
    </Loaded>
  );
}
