# Frontend rules

React 19 + TypeScript (strict) + Vite, MUI for components, MUI DataGrid for tables.
Node 26 and npm. Run everything from `frontend/`: `npm install`, `npm run dev`.

The UI kit in Figma is the source of truth for every screen:
https://www.figma.com/design/6fXinCKEcNeSksB65pUMzv (read its "How to use" page first).

## Where code goes

| Folder                          | Holds                                                                                   | Never                        |
| ------------------------------- | --------------------------------------------------------------------------------------- | ---------------------------- |
| `src/app/`                      | App root: providers, routing, layout                                                    | feature logic                |
| `src/design-system/theme.ts`    | Every colour, font size, spacing and radius, with the same names as the Figma variables | values used only once        |
| `src/design-system/components/` | Shared components used by more than one feature                                         | feature-specific logic       |
| `src/features/<module>/`        | One folder per backend module: `pages/`, `components/`, `api.ts`                        | imports from another feature |
| `src/api/`                      | `schema.d.ts` generated from the backend's OpenAPI, and the HTTP client                 | hand edits to `schema.d.ts`  |
| `src/shared/`                   | Hooks and helpers used by more than one feature                                         |                              |

## Rules

- Before building or changing a screen, read `docs/requirements/frontend-design-system.md` and
  `docs/adr/frontend-design-system.md`, and compare the screen with its Figma frame.
- Before building a component, check `design-system/components/` and the Figma kit. If it
  exists, use it. If a feature needs it too, propose moving it to the design system.
- Never write a colour, font size or spacing value in a component. Take it from the theme
  (`theme.palette`, `theme.spacing()`, the typography variants). A missing value is added to
  `theme.ts` first, with the Figma variable name.
- Which colour name to use: the palette name when MUI has a slot for it (`"text.secondary"`,
  `"divider"`, `"primary.main"`, `"error.main"`). `tokens.color.*` only for colours with no
  slot (the tints, `heading`, `tableHeader`, `surfaceSecondary`, `topbarControl`) and where a
  raw CSS string is needed, e.g. `` `2px solid ${tokens.color.accent}` ``.
- Orange is only for highlights: one primary button per screen, the active menu item, the
  active tab. Text on orange is always dark.
- Every screen that loads data shows the empty, loading and error states from the design
  system.
- UI text is English, plain and specific: buttons say what they do, errors say what went
  wrong and how to fix it.
- Components are function components with typed props. No `any`.
- Pages call the backend only through `src/api/`; until an endpoint exists, use a mock that
  follows the API contract.
- `src/api/schema.d.ts` is regenerated with `npm run api:generate`; CI fails if it is out of
  date.
- Never put API keys or lab data in the frontend.

## Tests

Vitest + Testing Library, next to the file they test (`Button.tsx` → `Button.test.tsx`).
Test what the user sees and does (text, roles, clicks), not implementation details.

## Checks before finishing

Run the frontend checks listed in "Run the checks" in `docs/development.md`, the same steps
CI runs. All must pass.
