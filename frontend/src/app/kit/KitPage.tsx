import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";

import {
  DataTable,
  EmptyState,
  ErrorState,
  FormWizard,
  LoadingState,
  PageHeader,
  StatusBadge,
  type Status,
} from "../../design-system";
import { tokens } from "../../design-system/theme";

const BUTTON_VARIANTS = [
  { name: "Primary", props: { variant: "contained" } },
  { name: "Secondary", props: { variant: "outlined" } },
  { name: "Text", props: { variant: "text" } },
  { name: "Danger", props: { variant: "contained", color: "error" } },
] as const;

const BUTTON_STATES = [
  { name: "Default", props: {} },
  { name: "Disabled", props: { disabled: true } },
  { name: "Loading", props: { loading: true, loadingPosition: "start" } },
] as const;

const STATUSES: { name: string; status: Status }[] = [
  { name: "Queued", status: "queued" },
  { name: "Running", status: "running" },
  { name: "Done", status: "done" },
  { name: "Done with skipped", status: "doneWithSkipped" },
  { name: "Failed", status: "failed" },
];

const TEXT_STYLES = [
  { name: "Page title", variant: "pageTitle", sample: "Datasets" },
  { name: "Section title", variant: "sectionTitle", sample: "Ingestion report" },
  { name: "Body", variant: "body", sample: "3,104,552 posts from 10,288 authors were kept." },
  { name: "Body strong", variant: "bodyStrong", sample: "Upload data" },
  { name: "Small", variant: "small", sample: "Uploaded 12 Nov 2026 by Omri" },
  { name: "Label", variant: "label", sample: "Rejected rows" },
] as const;

const TABLE_COLUMNS = [
  { field: "name", headerName: "Name", flex: 1 },
  { field: "posts", headerName: "Posts", width: 160 },
];
const TABLE_ROWS = [
  { id: 1, name: "pandora_v1", posts: "3,104,552" },
  { id: 2, name: "twitter_mh", posts: "2,410,907" },
];

// tokens.color.accentDark -> "color/accent-dark", the variable's name in Figma.
const figmaName = (key: string) => "color/" + key.replace(/[A-Z]/g, (c) => "-" + c.toLowerCase());

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Box component="section" sx={{ mb: tokens.space["2xl"] }}>
      <Typography variant="sectionTitle" sx={{ color: tokens.color.heading }}>
        {title}
      </Typography>
      <Box sx={{ mt: tokens.space.md }}>{children}</Box>
    </Box>
  );
}

/** One state of a component, named the way the Figma kit names it. */
function Example({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <Box sx={{ mb: tokens.space.lg }}>
      <Typography variant="small" sx={{ display: "block", color: "text.secondary", mb: 1 }}>
        {name}
      </Typography>
      {children}
    </Box>
  );
}

function WizardExample() {
  const [mapped, setMapped] = useState(false);
  const steps = [
    {
      label: "Choose files",
      isValid: true,
      content: <Typography variant="body">Step one content</Typography>,
    },
    {
      label: "Map columns",
      isValid: mapped,
      content: (
        <Button variant="outlined" onClick={() => setMapped(true)}>
          Map columns
        </Button>
      ),
    },
    {
      label: "Ingestion report",
      isValid: true,
      content: <Typography variant="body">Step three content</Typography>,
    },
  ];
  return (
    <FormWizard
      steps={steps}
      finishLabel="Upload dataset"
      onCancel={() => setMapped(false)}
      onFinish={() => undefined}
    />
  );
}

/** Every component in the kit, in every state it has, for comparing with Figma by eye. */
export function KitPage() {
  return (
    <Box sx={{ maxWidth: 1000, mx: "auto", p: tokens.space["2xl"] }}>
      <PageHeader
        title="UI kit"
        description="Every component, in every state, named as in the Figma kit. Development only."
      />

      <Box sx={{ mt: tokens.space.xl }}>
        <Section title="Colours">
          <Box sx={{ display: "flex", flexWrap: "wrap", gap: tokens.space.md }}>
            {Object.entries(tokens.color).map(([key, value]) => (
              <Box key={key} sx={{ width: 140 }}>
                <Box
                  sx={{
                    height: 56,
                    bgcolor: value,
                    border: 1,
                    borderColor: tokens.color.surfaceSecondary,
                    borderRadius: tokens.radius.sm,
                  }}
                />
                <Typography variant="bodyStrong" sx={{ display: "block" }}>
                  {figmaName(key)}
                </Typography>
                <Typography variant="small" sx={{ color: "text.secondary" }}>
                  {value}
                </Typography>
              </Box>
            ))}
          </Box>
        </Section>

        <Section title="Typography · Open Sans">
          {TEXT_STYLES.map(({ name, variant, sample }) => (
            <Example key={name} name={name}>
              <Typography variant={variant}>{sample}</Typography>
            </Example>
          ))}
        </Section>

        <Section title="Button">
          {BUTTON_VARIANTS.flatMap((variant) =>
            BUTTON_STATES.map((state) => (
              <Example
                key={variant.name + state.name}
                name={"Variant=" + variant.name + ", State=" + state.name}
              >
                <Button {...variant.props} {...state.props}>
                  Button
                </Button>
              </Example>
            )),
          )}
        </Section>

        <Section title="Status badge">
          {STATUSES.map(({ name, status }) => (
            <Example key={status} name={"Status=" + name}>
              <StatusBadge status={status} />
            </Example>
          ))}
          <Example name="Status=Done with skipped, with a custom label">
            <StatusBadge status="doneWithSkipped" label="Done · 37 skipped" />
          </Example>
        </Section>

        <Section title="Page header">
          <PageHeader
            title="Page title"
            description="One line that says what this page is for."
            action={<Button variant="contained">Primary action</Button>}
          />
        </Section>

        <Section title="Table">
          <DataTable rows={TABLE_ROWS} columns={TABLE_COLUMNS} />
        </Section>

        <Section title="State">
          <Example name="Type=Empty">
            <EmptyState
              title="Nothing here yet"
              description="Say what will appear here and how to add the first one."
            />
          </Example>
          <Example name="Type=Loading (table)">
            <LoadingState variant="table" />
          </Example>
          <Example name="Type=Loading (spinner)">
            <LoadingState />
          </Example>
          <Example name="Type=Error">
            <ErrorState description="Say what failed and what to do." onRetry={() => undefined} />
          </Example>
        </Section>

        <Section title="Template · Wizard (FormWizard)">
          <WizardExample />
        </Section>
      </Box>
    </Box>
  );
}
