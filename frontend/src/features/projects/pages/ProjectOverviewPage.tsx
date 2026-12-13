import Button from "@mui/material/Button";
import { Link } from "react-router";

import { CardGrid, EmptyState, PageHeader, SectionCard } from "../../../design-system";
import { formatDate } from "../../../shared/format";
import { useProject, roleLabel } from "../project";

// Datasets and runs come with their own modules, so these sections stay empty until then.
function NotAvailableYet({ title, what }: { title: string; what: string }) {
  return (
    <SectionCard title={title}>
      <EmptyState
        title="Nothing to show yet"
        description={`${what} will appear here once this part of the platform is connected.`}
      />
    </SectionCard>
  );
}

/** The project at a glance. */
export function ProjectOverviewPage() {
  const project = useProject();

  return (
    <>
      <PageHeader
        title={project.name}
        description={`Created ${formatDate(project.created_at)} · Your role: ${roleLabel(project.my_role)}`}
        action={
          <Button variant="outlined" component={Link} to="datasets/upload">
            Upload dataset
          </Button>
        }
      />
      <NotAvailableYet title="Summary" what="Dataset and run counts" />
      <CardGrid columns="repeat(2, 1fr)">
        <NotAvailableYet title="Recent runs" what="The latest runs" />
        <NotAvailableYet title="Datasets" what="The project's datasets" />
      </CardGrid>
    </>
  );
}
