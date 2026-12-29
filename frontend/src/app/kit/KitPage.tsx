import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useState } from "react";

import {
  BarChart,
  CheckboxField,
  DataTable,
  DateField,
  EmptyState,
  ErrorState,
  FileUpload,
  FormDialog,
  FormWizard,
  LineChart,
  LoadingState,
  MultiSelectField,
  PageHeader,
  SelectField,
  StatCard,
  StatusBadge,
  Toast,
  type BarSeries,
  type LineSeries,
  type Status,
  type ToastMessage,
} from "../../design-system";
import { POPULATION_COLORS, tokens } from "../../design-system/theme";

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
      <Typography variant="sectionTitle">{title}</Typography>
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

// The widths the components have in the Figma kit.
const FIELD_WIDTH = 320;
const FILE_UPLOAD_WIDTH = 440;
const STAT_CARD_WIDTH = 240;
// LineChart isn't in the Figma kit yet (built first under ADR 0003, #175); about half a page.
const LINE_CHART_WIDTH = 480;

// As wide as "Posts per author" in the Figma kit's Datasets · Details frame.
const BAR_CHART_WIDTH = 555;

const CHART_MONTHS = ["Jan 2026", "Feb 2026", "Mar 2026", "Apr 2026", "May 2026", "Jun 2026"];
const BAR_CHART_SERIES: BarSeries[] = [
  { label: "Doctors", color: POPULATION_COLORS[0], values: [412, 398, 455, 690, 1210, 1580] },
  { label: "Nurses", color: POPULATION_COLORS[1], values: [520, 505, 610, 930, 1720, 2240] },
];
const POST_COUNT_BUCKETS = ["1–10", "11–50", "51–100", "101–250", "251–500", "500+"];
const AUTHORS_PER_BUCKET = [610, 1240, 860, 790, 410, 210];
const LINE_CHART_SERIES: LineSeries[] = [
  {
    label: "Doctors",
    color: POPULATION_COLORS[0],
    values: [0.21, 0.24, null, 0.19, 0.22, 0.26],
    notes: ["412 authors", "398 authors", "no posts", "377 authors", "405 authors", "420 authors"],
  },
  {
    label: "Nurses",
    color: POPULATION_COLORS[1],
    values: [0.28, 0.25, 0.27, 0.3, null, 0.31],
    notes: ["310 authors", "322 authors", "301 authors", "296 authors", "no posts", "318 authors"],
  },
];

// The examples from the Figma kit's Toast frame.
const TOASTS: ToastMessage[] = [
  { tone: "success", message: "Dataset uploaded. 3,104,552 posts kept." },
  { tone: "info", message: "Run queued. It starts when a worker is free." },
  { tone: "warning", message: "Run finished with 37 skipped rows." },
  { tone: "error", message: "Upload failed: the connection was lost. Try again." },
];

const TONE_NAMES = { success: "Success", info: "Info", warning: "Warning", error: "Error" };

const QUESTIONNAIRES = [
  { value: "phq9", label: "PHQ-9 · v2" },
  { value: "gad7", label: "GAD-7 · v1" },
  { value: "big5", label: "Big Five (demo) · v1" },
];

const SAMPLE_FILE = new File(["post_id,author_id,text\n1,7,hello\n"], "posts.csv", {
  type: "text/csv",
});

function SelectExample() {
  const [value, setValue] = useState("");
  return (
    <SelectField
      label="Questionnaire"
      value={value}
      options={QUESTIONNAIRES}
      onChange={setValue}
      placeholder="Choose a questionnaire"
      helperText="Private and public questionnaires."
    />
  );
}

const LANGUAGES = [
  { value: "en", label: "en · 600,000 posts" },
  { value: "he", label: "he · 212,000 posts" },
  { value: "ar", label: "ar · 4,300 posts" },
];

function MultiSelectExample() {
  const [value, setValue] = useState<string[]>([]);
  return (
    <MultiSelectField
      label="Languages"
      value={value}
      options={LANGUAGES}
      onChange={setValue}
      placeholder="All languages"
      helperText="Once you choose a language, posts without one are left out."
    />
  );
}

function DateExample() {
  const [value, setValue] = useState("2021-03-01");
  return (
    <DateField label="From" value={value} onChange={setValue} min="2020-03-01" max="2021-12-31" />
  );
}

function CheckboxExample() {
  const [checked, setChecked] = useState({ country: false, mbti: true });
  return (
    <Box sx={{ display: "flex", gap: tokens.space.lg }}>
      {(["country", "mbti"] as const).map((column) => (
        <CheckboxField
          key={column}
          label={column}
          checked={checked[column]}
          onChange={(value) => setChecked((previous) => ({ ...previous, [column]: value }))}
        />
      ))}
    </Box>
  );
}

function CloseOnlyDialogExample() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant="outlined" onClick={() => setOpen(true)}>
        Open
      </Button>
      <FormDialog
        open={open}
        title="Add a model"
        description="Each row acts by itself, so there is nothing to confirm."
        cancelLabel="Close"
        onCancel={() => setOpen(false)}
      />
    </>
  );
}

function DialogExample({ destructive }: { destructive?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant="outlined" onClick={() => setOpen(true)}>
        Open
      </Button>
      <FormDialog
        open={open}
        title={destructive ? "Delete pandora_v1?" : "Run the questionnaire?"}
        description={
          destructive
            ? "Its 3,104,552 posts and every result computed from them will be deleted. This can't be undone."
            : "It runs on 10,288 authors and takes about 2 hours."
        }
        confirmLabel={destructive ? "Delete dataset" : "Run questionnaire"}
        destructive={destructive}
        onConfirm={() => setOpen(false)}
        onCancel={() => setOpen(false)}
      />
    </>
  );
}

function FileUploadExample() {
  const [file, setFile] = useState<File | null>(null);
  return <FileUpload label="Authors CSV" file={file} onFileChange={setFile} />;
}

/** Every component in the kit, in every state it has, for comparing with Figma by eye. */
export function KitPage() {
  return (
    <Box sx={{ maxWidth: 1000, mx: "auto", p: tokens.space["2xl"] }}>
      {/* CI looks for this description in the production build; change it there too. */}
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

        <Section title="Dropdown (SelectField)">
          <Box sx={{ width: FIELD_WIDTH }}>
            <Example name="State=Closed (click it for State=Open)">
              <SelectExample />
            </Example>
            <Example name="State=Error">
              <SelectField
                label="Questionnaire"
                value=""
                options={QUESTIONNAIRES}
                onChange={() => undefined}
                placeholder="Choose a questionnaire"
                error="Choose a questionnaire to continue."
                required
              />
            </Example>
            <Example name="State=Disabled">
              <SelectField
                label="Questionnaire"
                value=""
                options={QUESTIONNAIRES}
                onChange={() => undefined}
                placeholder="Choose a questionnaire"
                helperText="Private and public questionnaires."
                disabled
              />
            </Example>
          </Box>
        </Section>

        <Section title="Dropdown · multiple (MultiSelectField) · not in the kit yet">
          <Box sx={{ width: FIELD_WIDTH }}>
            <Example name="Nothing chosen (click it to choose several)">
              <MultiSelectExample />
            </Example>
            <Example name="Two chosen">
              <MultiSelectField
                label="Languages"
                value={["en", "he"]}
                options={LANGUAGES}
                onChange={() => undefined}
                placeholder="All languages"
              />
            </Example>
            <Example name="State=Error">
              <MultiSelectField
                label="Languages"
                value={[]}
                options={LANGUAGES}
                onChange={() => undefined}
                placeholder="All languages"
                error="This dataset has no language column. Clear Languages."
              />
            </Example>
            <Example name="State=Disabled">
              <MultiSelectField
                label="Languages"
                value={[]}
                options={LANGUAGES}
                onChange={() => undefined}
                placeholder="All languages"
                disabled
              />
            </Example>
          </Box>
        </Section>

        <Section title="Text input · Type=Date (DateField) · not in the kit yet">
          <Box sx={{ width: FIELD_WIDTH }}>
            <Example name="A day, its calendar bounded by the first and last post day">
              <DateExample />
            </Example>
            <Example name="State=Error">
              <DateField
                label="To"
                value="2022-01-15"
                onChange={() => undefined}
                min="2020-03-01"
                max="2021-12-31"
                error="Choose a date from 1 Mar 2020 to 31 Dec 2021."
              />
            </Example>
            <Example name="State=Disabled">
              <DateField label="From" value="" onChange={() => undefined} disabled />
            </Example>
          </Box>
        </Section>

        <Section title="Checkbox (CheckboxField)">
          <CheckboxExample />
        </Section>

        <Section title="File upload (FileUpload)">
          <Box sx={{ width: FILE_UPLOAD_WIDTH }}>
            <Example name="State=Empty (drag a file onto it for State=Drag over)">
              <FileUploadExample />
            </Example>
            <Example name="State=Uploading">
              <FileUpload
                label="Posts CSV"
                file={SAMPLE_FILE}
                uploadedBytes={SAMPLE_FILE.size / 2}
                onFileChange={() => undefined}
              />
            </Example>
            <Example name="State=Done">
              <FileUpload label="Posts CSV" file={SAMPLE_FILE} onFileChange={() => undefined} />
            </Example>
            <Example name="State=Error">
              <FileUpload
                label="Posts CSV"
                file={null}
                error="This file isn't a CSV. Choose a .csv file."
                onFileChange={() => undefined}
              />
            </Example>
          </Box>
        </Section>

        <Section title="Card · Type=Stat (StatCard)">
          <Box sx={{ width: STAT_CARD_WIDTH }}>
            <StatCard label="Posts kept" value={3104552} caption="of 3,250,018 read" />
          </Box>
        </Section>

        <Section title="Bar chart (BarChart) · not in the kit yet">
          <Box sx={{ width: BAR_CHART_WIDTH, maxWidth: "100%" }}>
            <Example name="Stacked by population; untick a population to hide it">
              <BarChart
                label="Posts per month"
                layout="stacked"
                categories={CHART_MONTHS}
                series={BAR_CHART_SERIES}
              />
            </Example>
            <Example name="One series">
              <BarChart
                label="Authors by number of posts"
                categories={POST_COUNT_BUCKETS}
                series={[
                  { label: "Authors", color: tokens.color.accent, values: AUTHORS_PER_BUCKET },
                ]}
              />
            </Example>
          </Box>
        </Section>

        <Section title="Line chart (LineChart) · not in the kit yet">
          <Box sx={{ width: LINE_CHART_WIDTH, maxWidth: "100%" }}>
            <Example name="Two series, each with a gap; hover or use the arrow keys">
              <LineChart
                label="Fear"
                categories={CHART_MONTHS}
                series={LINE_CHART_SERIES}
                min={0}
                max={0.4}
              />
            </Example>
          </Box>
        </Section>

        <Section title="Dialog (FormDialog)">
          <Example name="Type=Confirm">
            <DialogExample />
          </Example>
          <Example name="Type=Destructive">
            <DialogExample destructive />
          </Example>
          <Example name="Close only">
            <CloseOnlyDialogExample />
          </Example>
        </Section>

        <Section title="Toast (useToast)">
          {TOASTS.map((toast) => (
            <Example key={toast.tone} name={"Type=" + TONE_NAMES[toast.tone]}>
              <Toast {...toast} onClose={() => undefined} />
            </Example>
          ))}
        </Section>
      </Box>
    </Box>
  );
}
