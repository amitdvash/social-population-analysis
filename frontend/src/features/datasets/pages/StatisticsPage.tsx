import Button from "@mui/material/Button";
import { Link, useSearchParams } from "react-router";

import { EmptyState, PageHeader } from "../../../design-system";
import { DatasetPicker } from "../../../shared/DatasetPicker";
import { Loaded } from "../../../shared/Loaded";
import { useLoad } from "../../../shared/useLoad";
import { useProjectId } from "../../../shared/useProjectId";
import { listDatasets } from "../api";
import { DatasetStatistics } from "../components/DatasetStatistics";

/** A project's first page: the statistics of one of its datasets, the newest until another is chosen. */
export function StatisticsPage() {
  const projectId = useProjectId();
  const [searchParams, setSearchParams] = useSearchParams();
  const { load, retry } = useLoad(["datasets", projectId], () => listDatasets(projectId));

  return (
    <>
      <PageHeader
        title="Statistics"
        description="The size, dates and posts of each dataset in this project."
      />
      <Loaded load={load} onRetry={retry} errorMessage="The datasets didn't load.">
        {(datasets) => {
          if (datasets.length === 0) {
            return (
              <EmptyState
                title="No datasets yet"
                description="Upload a dataset to this project to see its statistics."
                action={
                  <Button variant="contained" component={Link} to="datasets/upload">
                    Upload dataset
                  </Button>
                }
              />
            );
          }
          const chosenId = searchParams.get("dataset");
          const dataset =
            chosenId === null
              ? datasets[0]
              : datasets.find((candidate) => String(candidate.id) === chosenId);
          return (
            <>
              <DatasetPicker
                datasets={datasets}
                value={dataset?.id ?? null}
                onChange={(datasetId) =>
                  setSearchParams({ dataset: String(datasetId) }, { replace: true })
                }
              />
              {dataset ? (
                <DatasetStatistics dataset={dataset} />
              ) : (
                <EmptyState
                  title="This dataset isn't in this project"
                  description="It may have been deleted. Choose another one above."
                />
              )}
            </>
          );
        }}
      </Loaded>
    </>
  );
}
