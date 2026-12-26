# Frontend

React 19 + TypeScript + Vite + MUI. The rules for writing code here are in
[AGENTS.md](AGENTS.md); the design lives in the
[Figma kit](https://www.figma.com/design/6fXinCKEcNeSksB65pUMzv) (read its "How to use" page first).

```
npm install
npm run dev     # http://localhost:5173
```

Before you push, run the frontend checks in
[`docs/development.md`](../docs/development.md#8-run-the-checks), the same steps CI runs.

## Calling the API

`npm run dev` proxies `/api` to the backend on port 8000 (`docker compose up`). Call it from your
module's `api.ts` with the typed client in `src/api/`:

```ts
import { api, unwrap } from "../../api/client";

export function getProject(projectId: number) {
  return unwrap(
    api.GET("/api/projects/{project_id}", { params: { path: { project_id: projectId } } }),
  );
}
```

`unwrap` returns the typed data or throws an `ApiError` (`status`, `code`, `message`, `details`).
The types come from `src/api/schema.d.ts`; after a backend change to the API, run
`npm run api:generate` (needs `uv`) and commit the result. CI fails if it is out of date.

## How to add a page in 5 minutes

The Datasets page is the example: `src/features/datasets/`.

> **Reference only.** It shows the page pattern, not a finished screen. Its columns will change with
> the real `DatasetOut`, it has no status column yet (whether it gets one depends on an open
> question in `docs/requirements/datasets-upload.md`), it has no Upload button, its empty state
> has no way forward, and a row leads nowhere yet. The final UI comes with the datasets feature.

1. **Make the page.** Create `src/features/<module>/pages/<Name>Page.tsx`. It starts with
   `PageHeader`, then your content. The top bar and left menu come from the app, so don't add them.

   ```tsx
   import { PageHeader } from "../../../design-system";

   export function RunsPage() {
     return <PageHeader title="Runs" description="Every analysis run in this project." />;
   }
   ```

2. **Get data through your module's `api.ts`.** Until the endpoint exists, return a mock in the
   shape of the planned response (see `features/datasets/api.ts`).

3. **Show all the states.** A screen that loads data shows `LoadingState` while it waits,
   `ErrorState` (with `onRetry`) when it fails, `EmptyState` when there is nothing, and
   `DataTable` when there are rows. `DatasetsPage.tsx` shows the whole pattern.

4. **Register the route and the menu item** in `src/app/AppRoutes.tsx`: add a lazy `<Route>`
   under the layout, and one entry in `PROJECT_NAV`.

5. **Test what the user sees.** Next to the page, `<Name>Page.test.tsx`: the rows, and each of the
   loading, empty and error states. Mock your `api.ts` with `vi.mock("../api")`.

### Rules

Every page follows the rules in [AGENTS.md](AGENTS.md): build from the design system, take every
colour, size and space from the theme, one orange button per screen. `npm run lint` (and CI) fails
on a hand-written colour.
