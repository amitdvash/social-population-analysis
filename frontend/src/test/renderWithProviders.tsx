import { ThemeProvider } from "@mui/material/styles";
import { render } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";

import { ToastProvider } from "../design-system";
import { theme } from "../design-system/theme";
import { DatasetUploadsProvider } from "../features/datasets/DatasetUploadsProvider";
import { TestQueryProvider } from "./TestQueryProvider";

type Options = {
  /** The address the test starts at. */
  url?: string;
  /** The route pattern `ui` is rendered at, so it can read its params, e.g. ":projectId". */
  path?: string;
  /** More routes, for pages the test navigates to. */
  routes?: React.ReactNode;
};

/** Renders `ui` with the app's providers (theme, query cache, toasts, uploads) and a router. */
export function renderWithProviders(
  ui: React.ReactNode,
  { url = "/", path = "*", routes }: Options = {},
) {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <ToastProvider>
          <DatasetUploadsProvider>
            <MemoryRouter initialEntries={[url]}>
              <Routes>
                <Route path={path} element={ui} />
                {routes}
              </Routes>
            </MemoryRouter>
          </DatasetUploadsProvider>
        </ToastProvider>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}
