# Requirements: frontend design system (C1–C6)

Companion to [`adr`](../adr/frontend-design-system.md) (the C0 decisions). Covers
the plan in PR #33: theme, shared components, the first real page and the `/kit`
gallery. The Figma kit (issue #28) is the source of truth:
https://www.figma.com/design/6fXinCKEcNeSksB65pUMzv. Names and values below are
read from it; if they disagree, Figma wins and this file is updated.

## User stories

**As a teammate building a screen**, I want to copy a page template from the kit
and build it from shared components with the same names, so that I never design
anything and every page looks the same.

**Given** I copied a template from the Figma page "2 · Page templates"
**When** I build it in `frontend/src/features/<module>/pages/`
**Then** every part of it has a component in `src/design-system/` (or an MUI
component styled by the theme) with the name from the "From Figma to code" table
on "1 · Start here", and I don't write any colour, size, spacing or radius myself.

**Given** I write `color: "#f7941e"` or `sx={{ bgcolor: "#fff" }}` in a component
**When** I run `npm run lint` locally or CI runs it
**Then** lint fails and tells me to use a token from `theme.ts`.

**Given** a page loads data
**When** the data is loading, empty, or the request failed
**Then** the page shows `LoadingState`, `EmptyState` or `ErrorState` in the content
area, below the `PageHeader`, in place of the table.

**Given** I want to check a component against Figma
**When** I open `/kit` in the dev server
**Then** I see every shared component in every state from the kit, side by side
with its Figma name, and `/kit` doesn't exist in the production build.

**Given** I add a new list page
**When** I follow `frontend/README.md` "How to add a page in 5 minutes"
**Then** I end up with a page like the Datasets list (C5), with its three states
and a test, without opening any other file for reference.

## C1: tokens (`src/design-system/theme.ts`)

`theme.ts` exports `tokens` (plain values, Figma names in camelCase) and `theme`
(the MUI theme built from them). Components read from `theme` through MUI
(`sx`, `styled`, `useTheme`); `tokens` is for the rare value MUI has no slot for.

Naming: `color/accent-dark` → `tokens.color.accentDark`, `space/md` →
`tokens.space.md`, `radius/pill` → `tokens.radius.pill`. `space/2xl` keeps its
name as `tokens.space["2xl"]`.

### Colours

| Figma | Token | Value | MUI slot |
|---|---|---|---|
| color/accent | `accent` | `#f7941e` | `palette.primary.main` |
| color/accent-dark | `accentDark` | `#f37421` | `palette.primary.dark` (hover) |
| color/accent-tint | `accentTint` | `#fef0df` | `palette.primary.light` (active nav, selected option) |
| color/heading | `heading` | `#58595b` | top bar, page and section titles |
| color/text | `text` | `#2b2c2e` | `palette.text.primary`, `palette.primary.contrastText` |
| color/text-secondary | `textSecondary` | `#828487` | `palette.text.secondary` |
| color/text-disabled | `textDisabled` | `#a7a9ac` | `palette.text.disabled` |
| color/border | `border` | `#9b9da0` | `palette.divider`, input outlines |
| color/surface | `surface` | `#ffffff` | `palette.background.paper` |
| color/surface-secondary | `surfaceSecondary` | `#cfd6da` | |
| color/table-header | `tableHeader` | `#eef1f3` | DataGrid header row, skeleton rows |
| color/topbar-control | `topbarControl` | `#6d6e70` | project switcher in the top bar |
| color/disabled | `disabled` | `#e4e7e9` | `palette.action.disabledBackground` |
| color/overlay | `overlay` | `#2b2c2e` | dialog backdrop (opacity: see open questions) |
| color/success, -tint | `success`, `successTint` | `#2e7d32`, `#e8f5e9` | `palette.success.main / light` |
| color/warning, -tint | `warning`, `warningTint` | `#a35200`, `#fff4e5` | `palette.warning.main / light` |
| color/error, -tint | `error`, `errorTint` | `#d32f2f`, `#fdecea` | `palette.error.main / light` |
| color/error-dark | `errorDark` | `#b3261e` | `palette.error.dark` (Danger button hover) |
| color/info, -tint | `info`, `infoTint` | `#0277bd`, `#e5f6fd` | `palette.info.main / light` |
| chart/accent-light | `chartAccentLight` | `#fbc483` | |
| chart/population-1 … 4 | `chartPopulation1` … `chartPopulation4` | `#c05800`, `#15325f`, `#2a6b45`, `#702c7e` | `POPULATION_COLORS`, in this order (#234) |
| chart/unassigned-population | `unassignedPopulation` | `#8c8c8c` | authors without a population, "No population" (#234) |
| chart/grid | `chartGrid` | `#eef1f3` | guide lines behind `BarChart`'s bars |

`primary.contrastText` is `color/text`, never white: text on orange is always dark.

The population colours (#234, approved by Omri) each have at least 3:1 contrast on white,
stay apart under protanopia, deuteranopia and tritanopia, and are at least 0.03 apart in
luminance (about 9 L*), so they stay apart in grayscale; `theme.test.ts` checks the contrast
and the spread. A chart not split by population keeps `accent` ("All authors").

### Spacing, radius, shadow

| Figma | Token | Value |
|---|---|---|
| space/xs, sm, md, lg, xl, 2xl | `space.xs` … `space["2xl"]` | 4, 8, 16, 24, 32, 40 px |
| radius/sm | `radius.sm` | 6 px (buttons, inputs) |
| radius/md | `radius.md` | 8 px (cards, tables, menus) |
| radius/lg | `radius.lg` | 12 px (dialogs, panels) |
| radius/pill | `radius.pill` | 999 px (badges) |
| Shadow/Raised | `shadow.raised` | `0 4px 16px #2b2b2e29` (menus, dialogs, toasts) |

Space and radius tokens are **px strings** (`"16px"`), not numbers. MUI's `sx`
multiplies a bare number by `theme.spacing` for padding/margin/gap and by
`shape.borderRadius` for `borderRadius`, so `borderRadius: 6` would render 24 px.
`theme.shape.borderRadius` is `radius.sm`, so MUI's own components default to it.

### Text styles

Six MUI typography variants with the Figma names. The MUI defaults (`h1`–`h6`,
`body1`, `body2`, `subtitle*`, `caption`, `overline`) are turned off in
`variantMapping` and TypeScript, so `variant="h4"` doesn't compile.

| Figma | Variant | Font | HTML element | Use |
|---|---|---|---|---|
| Page title | `pageTitle` | Bold 24/32 | `h1` | one per screen, in `PageHeader` |
| Section title | `sectionTitle` | SemiBold 18/26 | `h2` | inside a page, cards, dialogs |
| Body | `body` | Regular 14/20 | `p` | default text, table cells, inputs |
| Body strong | `bodyStrong` | SemiBold 14/20 | `p` | buttons, field labels |
| Small | `small` | Regular 12/16 | `p` | helper text, captions |
| Label | `label` | Bold 12/16, caps | `span` | table headers, group labels |

All Open Sans, from `@fontsource/open-sans` weights 400, 600 and 700 only.

### ESLint rule

A `no-restricted-syntax` rule in `eslint.config.js`, everywhere except
`src/design-system/theme.ts`, fails on string literals matching `#rgb`, `#rrggbb`,
`#rrggbbaa`, `rgb(`, `rgba(`, `hsl(`. Tests (`*.test.tsx`) are not exempt. The
message says: "Use a colour from theme.ts (tokens.color / theme.palette). Missing?
Add it to Figma first, then theme.ts."

### Acceptance

- Every variable and text style in the kit's Foundations has a token, with the
  same value. A test compares `tokens` against a checked-in snapshot.
- A `Button variant="contained"` renders orange with dark text.
- Lint fails on a hex colour in any file except `theme.ts`.

## C2–C4: components

All live in `src/design-system/components/<Name>/<Name>.tsx` with a test next to
them, and are exported from `src/design-system/index.ts`. Props are the minimum
the Figma variants need; nothing for cases the kit doesn't show.

### AppShell (C2) · Figma: Top bar + Left menu + Nav item

```ts
type NavItem = { label: string; to: string; badgeCount?: number };
type AppShellProps = {
  projectName?: string;        // top bar "Project: …" switcher; hidden outside a project
  navItems?: NavItem[];        // left menu; omitted outside a project
  children: React.ReactNode;   // the page
};
```

- Top bar: 56 px, background `heading`, white app name, global links (Projects,
  Settings, Admin), user initial and name, and a Log out icon button. The logo mark is
  two linked groups of people (two triangles of nodes joined by a curve).
- Avatar: orange circle with a dark initial, the user's identity mark. With the logo's
  square, it is where orange is used for something other than a highlight.
- Left menu: 232 px, background `surface`. Active item (from the router, not a
  prop): `accentTint` background, 3 px `accent` left border, Body strong. Optional
  orange count badge (e.g. Runs · 2).
- Content: padding `xl` top, `2xl` sides.
- C2 renders the top bar's links and switcher; wiring them to real data (user,
  projects, Admin only for admins) belongs to the platform module, not here.

### PageHeader (C2) · Figma: Page header

```ts
type PageHeaderProps = {
  title: string;               // Page title, rendered as the page's only h1
  description?: string;        // one line, Body, textSecondary
  action?: React.ReactNode;    // at most one primary Button, right-aligned
};
```

### StatusBadge (C2) · Figma: Status badge

```ts
type StatusBadgeProps = {
  status: "queued" | "running" | "done" | "doneWithSkipped" | "failed";
  label?: string;              // overrides the default text, e.g. "Done · 37 skipped"
};
```

| status | Default label | Colours (text / background) |
|---|---|---|
| queued | Queued | `textSecondary` / `tableHeader` |
| running | Running | `info` / `infoTint` |
| done | Done | `success` / `successTint` |
| doneWithSkipped | Done with skipped | `warning` / `warningTint` |
| failed | Failed | `error` / `errorTint` |

Pill radius, Small text, dot before the label. Each module maps its own statuses
to these five (a dataset that is ingesting is `running` with `label="Ingesting"`).
Colour is never the only signal: the label is always there.

### DataTable (C3) · Figma: Table, Table row

A thin wrapper over MUI `DataGrid` that fixes the kit's look and the behaviour every
list needs. It takes `DataGrid`'s `rows`, `columns`, `getRowId` and `onRowClick`
and passes them through; it doesn't take `loading`/empty/error state, the page
shows the State components instead.

- Header row `tableHeader` background, Label text. Rows 37 px, Body text.
- Hover and Selected row states from the kit (Selected: `accentTint`).
- Sorting and paging on by default, 25 rows per page. No column menu, no checkbox
  selection, no density toggle.
- Border `border`, radius `md`.
- Optional `serverPagination` (`rowCount`, `page`, `onPageChange`, `loading`) for a list
  the server pages: `rows` are the current page, `page` counts from 0, and `loading`
  keeps the shown rows while the next page arrives. The table asks the server for pages of
  its exported `PAGE_SIZE`. Column sorting is off, because
  sorting one page would mislead.

### EmptyState, LoadingState, ErrorState (C3) · Figma: State

```ts
type EmptyStateProps = { title: string; description: string; action?: React.ReactNode };
type LoadingStateProps = { variant?: "table" | "spinner" };  // table = spinner + skeleton rows
type ErrorStateProps = { title?: string; description: string; onRetry: () => void };
```

- Empty: inbox icon, Section title, Body text, optional primary Button.
- Loading: orange spinner and "Loading…". `table` adds three skeleton rows
  (`tableHeader`); `spinner` alone for short waits.
- Error: `error` icon, title defaults to "Couldn't load this page", description
  says what failed and what to do, secondary "Try again" button calls `onRetry`.
- Each one has `role="status"` (Empty, Loading) or `role="alert"` (Error).

### FormWizard (C4) · Figma: Template · Wizard

```ts
type WizardStep = {
  label: string;
  content: React.ReactNode;
  isValid: boolean;            // Next is disabled until true
};
type FormWizardProps = {
  steps: WizardStep[];
  onCancel: () => void;
  onFinish: () => void | Promise<void>;
  finishLabel: string;         // says what the last step does, e.g. "Upload dataset"
  describeError?: (error: unknown) => string | undefined; // replaces the generic failure text
};
```

- Stepper on top: done steps show a green check (`success` on `successTint`), the
  current one an orange number, later ones outlined grey.
- The current step's content inside a card (`radius.md`, `border`).
- Actions: Back (secondary, left, hidden on step 1); Cancel (text) and Next
  (primary) on the right. On the last step Next shows `finishLabel` and calls
  `onFinish`, with the Loading state while its promise runs.
- Nothing is saved before `onFinish`. The wizard keeps the current step; the page
  keeps the form values.
- Going Back keeps what was entered.
- A failed save shows "Couldn't finish" with Try again. When `describeError` returns a
  text, e.g. the API's message for a dataset name that is taken, that text replaces the
  generic one and Try again is hidden, since only changing an entry can fix it.

### CardGrid · not in Figma yet

```ts
type CardGridProps = {
  columns: string;             // desktop grid-template-columns, e.g. "repeat(3, 1fr)", "2fr 3fr"
  children: React.ReactNode;   // StatCards or SectionCards
};
```

- A row of cards on a detail page (stats, charts side by side), `md` gap.
- One column below `md`, so each card gets the phone's full width (issue #114).
- Extracted from nine page grids; Omri to add it to the kit.

### HoverDetails · not in Figma yet

```ts
type HoverDetailsProps = {
  details: React.ReactNode;    // text, or a few lines such as a KeyValueList; nothing to click
  placement?: "left" | "top";  // above or below when there is no room
  children: React.ReactNode;   // what is always in view
};
```

- Keeps a screen short: the details open on pointing, on keyboard focus and on a tap, and
  close with Escape, on moving away or with a tap elsewhere. A click or a tap keeps them open
  when the mouse moves away. Only one is open at a time. A screen reader reads them after the
  content.
- Only for extra information. What a user must know before acting stays in view.

## C5: Datasets list page

`src/features/datasets/pages/DatasetsPage.tsx`, built only from the kit: AppShell,
PageHeader ("Datasets", "Posts and authors uploaded to this project.", primary
action "Upload dataset"), DataTable with columns Name, Authors, Posts, Uploaded,
Status. Data comes from `src/features/datasets/api.ts`, which calls
`GET /api/projects/{project_id}/datasets`. Tests cover
the table, the three states, and that "Upload dataset" is the only primary button.

Plus `frontend/README.md`: "How to add a page in 5 minutes", using this page as the
example.

## C6: `/kit` gallery

A route registered only when `import.meta.env.DEV`. One section per Figma component,
each showing every state from the kit with its Figma name as the heading (e.g.
"Status badge · Status=Done with skipped"). Also the colour swatches and the six
text styles. No test beyond "renders without errors"; the gallery is for comparing
by eye.

## Non-functional

- **Accessibility:** text contrast at least 4.5:1 (this is why primary buttons use
  dark text on orange and why `warning` is the dark `#a35200`). Every interactive
  element is reachable and usable with the keyboard, with a visible focus ring.
- **Screen size:** desktop from 1280 px wide, as drawn in the kit (1440 px), and phones
  from 360 px wide in portrait, iOS Safari and Android Chrome (issue #114). The kit has no
  mobile frames; phones get the same components, adapted with MUI breakpoints:
  - Below `md` (900 px): the left menu and the global links move into a drawer behind a
    menu button in the top bar, which closes when a page is chosen. Touch targets
    (buttons, menu items, tabs, checkboxes) are at least 44 px; inputs use 16 px text so
    iOS doesn't zoom on focus. `CardGrid` stacks its cards in one column. The wizard
    shows only the current step's label. Tabs that don't fit scroll, with arrows.
  - Below `sm` (600 px): `FormDialog` is full screen; the app name and the user's name
    leave the top bar (the logo, avatar and Log out button stay).
  - Tables scroll sideways inside their card; a flexible column keeps at least 160 px on
    a phone. The page itself never scrolls sideways.
  - Full-height layouts use `100dvh` (falling back to `100vh`) and respect the safe-area
    insets (notch, home indicator).
  - At 1280 px and wider nothing changes. Omri to review the phone layouts and add
    mobile frames to the kit.
- **Offline server:** no runtime requests to Google Fonts or any CDN.
- **Bundle:** DataGrid loads only on pages that use it (lazy route).

## Out of scope

- Dark mode, right-to-left, landscape phone layouts.
- `ChartCard`. Charts are one shared `BarChart` (#161) inside a `SectionCard`.
- Real data behind the top bar (current user, project list), auth and routing guards.
- A Storybook. `/kit` serves the same purpose at a fraction of the setup.

## Gaps between the kit and the plan

The kit has parts the plan (C1–C6) doesn't cover yet. Each needs a decision before
the screen that uses it:

| Kit part | Needed by | Proposal |
|---|---|---|
| File upload (5 states) | Datasets › Upload (wizard step 1) | `FileUpload` component; MUI has none. Add to C4 or a new C4b |
| Card · Type=Stat | Template · Detail | `StatCard` (label + number), with C3 |
| Toast (bottom-left, 5 s, errors stay) | every action with feedback | Done: `useToast()` over MUI Snackbar; one toast at a time, a new one replaces it (#158) |
| Dialog · Confirm / Destructive | delete dataset, cancel run, delete run | Done: `FormDialog` with no fields; `destructive` makes the action red, Cancel is always left (#158) |
| Nav item count badge | Runs in the left menu | `badgeCount` on `NavItem` (included above) |
| Line chart (not in the kit) | Emotions › Over time | `LineChart`, on `/kit`. Built in code under Ran's ADR 0003 exception (16/12/2026, #175); pending Omri's approval and a Figma frame |
| Text input · Type=Date (not in the kit) | Emotions › Over time (From, To) | `type="date"` on `TextInputField` stays for other callers. `DateField` since #234, in the design system since #253 for the run-scope section too: the MUI X `DatePicker` (`@mui/x-date-pickers`, with `dayjs`), in English (en-GB, "01 Mar 2026") on any system language, its calendar bounded by the run's first and last post day. Approved by Omri (relayed by Ran, 25/12/2026); on `/kit` since #253; pending a Figma frame |
| Chart dashes and patterns (not in the kit) | Emotions charts and figures | Optional `LineSeries.dash` (solid, dashed, dotted, dash-dot, long dash) and `BarSeries.pattern` (solid, stripes, dots, cross-hatch, horizontal); `ChartLegend` draws a matching line or patterned swatch. Without them every chart is as before (`chartStyles.ts`, #234). Approved by Omri (relayed by Ran); pending a Figma frame |
| `BarChart` options (not in the kit) | Emotions › Overall | Optional `valueFormat` (tooltip values; counts by default), `rotateLabels` (every label shown: level when they fit side by side, else 45° when turned labels sit at least a line height and a gap apart, else upright; columns too narrow even for upright labels scroll sideways. Without it, labels that don't fit leave out every few as before; exported figures follow the same level/45°/upright rule) and `hidden` + `onHiddenChange` (a page holds the legend's unticked series). `roundAxisMax`, `barAxisTop`, `tickFormatFor`, `linePath`, `lonePoints` and `shownSeries` are exported (`chartScale.ts`), so a figure draws the screen's axis (#234). Approved by Omri (relayed by Ran) |
| Emotions · Over time frame (not in the kit) | Emotions, tab Over time | Tabs Over time / Overall under the stat cards, Over time first since #225; one `LineChart` per score. Built in code under Ran's ADR 0003 exception (16/12/2026, #175); pending Omri's approval and a Figma frame |
| Analysis runs list (no Figma frame) | Emotions, Questionnaires | One table for every analysis, `shared/AnalysisRunsTable`, from kit parts only, so the lists look and work the same. Questionnaires shows the questionnaire, the dataset and the LLM each in a line of its own, where its frame has separate columns, and in Posts at most how many the LLM read ("≤ 82,000"); its scope ends with "up to 20 posts per author". As on Emotions: `DataTable` with Run, Dataset and scope (#253: the dataset, and below it the run's populations and samples, dates and languages in up to two lines, all of it on hover; one column, so the list fits 1280 px; it takes the room the actions column leaves, so at 1280 px names and its header are cut while some run shows buttons ("Questionnaire and scope" already with Resume alone); it never shrinks under 112 px, past which the table scrolls sideways, as for a run queued for over an hour at 1280 px; on a phone it keeps the table's 160 px), Authors, Posts, Status, Progress, Started, Resume, Stop and Cancel; follows the Runs frame (#225). The Runs list has Stop too, from the same shared actions; pending Omri's frame |
| Dropdown · multiple (not in the kit) | Run forms › Languages | `MultiSelectField`: `SelectField`'s look with the kit's checkbox in each option; the menu stays open while choosing, and the field lists the chosen ones (#253). On `/kit`; pending Omri's frame |
| Run questionnaire (frame 98:289 out of date) | Questionnaires › Run questionnaire | A dialog opened from the runs list, like Emotions, where the frame has its own page with a Summary card beside the form; the summary is now the last section of the dialog. A "Minimum words per author" `TextInputField` follows Posts per author, which the frame does not have (#299). Starting opens the new run. Pending Omri's frame |
| Questionnaire results (frame out of date) | Questionnaires › results | Tabs Overall and Per item. Overall holds the chart, the authors and the downloads, as on Emotions; there is no separate Authors tab. Pending Omri's frame |
| Run scope, "What to analyze" (no Figma frame) | Emotions run dialog; Questionnaires › Run questionnaire; the generic run form (#230) | `shared/RunScopeSection`, from kit parts only: Authors to score, a sample seed once a population is sampled, From and To bounded by the dataset's first and last post day, Languages when the dataset mapped them, and the matching authors and posts (`KeyValueList`) with each sample's size next to its population. Spinner while loading, `ErrorState` with Try again, and a warning `Callout` that says why a choice can't start (#253). Omri asked to add and approve a frame. On Questionnaires the Summary counts the authors and posts that match it |
| Row actions: compact buttons (not in the kit) | Emotions, Questionnaires and Runs lists | Resume, Stop and Cancel with 8 px side padding and no minimum width, so all three fit a row at 1280 px (`useRunActions`, #225). The actions column is as wide as the most buttons one listed run shows: 224 px for all three, 147 px for Stop and Cancel, 50 px for none (#253); pending Omri |
| Resume dialog (no Figma frame) | Runs, Emotions, Questionnaires and run page | `shared/ResumeRunDialog`, from kit parts only: `FormDialog` with a Provider `SelectField` and callouts for a missing key, whose account pays and where posts go (#241). Shown only when a run can change provider, uses the user's own key or sends posts out; any other run resumes at once. Pending a frame (#237) |
| Run title (Runs frames out of date) | Runs list, run page, cancel dialog | One title, "<questionnaire or analysis> · <dataset>" and the run number (#133). The list shows it in one Run column, up to two lines with the number below and the full text on hover, where the frame (100:59) has separate Run and Dataset columns; the run page's heading carries the dataset, which the frame (100:332) puts in the description; the cancel dialog (141:529) asks with the same title. Pending Omri's frames |
| Amount left at an LLM provider (frames out of date) | Settings › LLM account; Questionnaires › Run questionnaire | From kit parts only (#260). Settings: a "Left on your <provider> account" card between the key and Danger zone, a `KeyValueList` with the kind of account and what is left for each model, and a warning `Callout` when nothing is left; the frame (103:59) has no such card. Run form: the amount left in each LLM option, in bold in the chosen model's note, and a warning `Callout` when the run needs more than is left; the frame (98:289) shows none of them. Pending Omri's frames (#237) |
| Models of an LLM provider (no Figma frame) | Settings › LLM account; Questionnaires › Run questionnaire | From kit parts only (#261). Settings: two columns of cards (one on a phone), with the key, what is left and Danger zone on the left, and on the right a "<provider> models" `SectionCard`, which the frame (103:59) does not have, with the groups "On from the start", "Turned off by you" (only when there are any), "Turned on by you" and "More models" (a search), and a Turn on or Turn off button in each row. Under it, a "Models on our own server" card has only the first two. Each row has only the name and the price, input / output; `HoverDetails` shows the full price, the context size, and what it means that a model is not tested or not available now. Run form: a small link "Turn models on or off in Settings" under the LLM field, the price of the chosen paid model, and a warning `Callout` when it is not tested; the frame (98:289) shows none of them. Pending Omri's frames |
| Posts leave the server (no Figma frame) | Run questionnaire; Resume dialog | `shared/SendPostsDialog`, a `FormDialog` that asks before a run on an outside model starts: a warning `Callout` with how many authors' posts go to which third party, which may store them or train on them, and for a paid model a `Callout` with who pays and the price. "Cancel" and "Send and start run" (#261). `ResumeRunDialog` shows the same callouts (`shared/SendPostsNotice`) and no second dialog. Pending Omri's frames |
| Delete run (no Figma frame) | Run page | An outlined "Delete run" button, only when the user may delete the run, and the destructive dialog with the run's title: "Keep run" and a red "Delete run". It then opens the Runs list with a toast (#208). Not in the lists; pending Omri's frame |
| Run parameters (run page frame out of date) | Run page, Parameters card | The first rows are "Dataset" (its name) and "Analyzed" (the populations, samples, dates and languages in one line, #264), where the frame (100:332) has separate rows such as Authors. Pending Omri's frame |
| Version page and new version notice (no Figma frame) | Admin › Version; every page, for admins | From kit parts only, except the command block (#305). Page: a "This installation" card, and for a newer version a card with its notes and a "How to install it" card with a warning `Callout`. The command is a plain monospace `<pre>` that scrolls sideways, which the kit has no part for. Notice: a `Callout` with a link above the page's content. Pending Omri's frames |

Button, Text input, Dropdown, Tabs, Progress bar and Card · Content are MUI
components styled only by the theme (C1), as the kit's mapping table says.

## Open questions (Figma)

1. `color/error-dark` and `Shadow/Raised` are used by components but aren't on the
   Foundations page. Add them there?
2. `space/xl` (32 px) is on the Foundations page but isn't returned as a bound
   variable. Is it a variable, or only a drawn sample?
3. `Label` letter spacing is 8. If that's 8 %, the token is `0.08em`; if 8 px, it's
   much wider than the screenshot suggests.
4. `color/overlay` is the same hex as `color/text`. What opacity does the dialog
   backdrop use?
5. The content area in the templates is light grey (≈ `#f4f4f4`), but there is no
   variable for it and the team guide says "white background". Which one?
6. In "Datasets · Upload" the stepper shows step 2 active while the content is
   "Choose files" (step 1).
