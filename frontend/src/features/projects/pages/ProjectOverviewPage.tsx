import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import { Link } from "react-router";

import { EmptyState, PageHeader, SectionCard } from "../../../design-system";
import { tokens } from "../../../design-system/theme";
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
      <Box sx={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: tokens.space.md }}>
        <NotAvailableYet title="Recent runs" what="The latest runs" />
        <NotAvailableYet title="Datasets" what="The project's datasets" />
      </Box>
    </>
  );
}
