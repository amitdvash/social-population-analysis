import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import { listTopicDatasets, startTopicRun } from "../api";
import { RunTopicModelingPage } from "./RunTopicModelingPage";

vi.mock("../api");

test("starts topic modeling with the chosen settings and opens Runs", async () => {
  vi.mocked(listTopicDatasets).mockResolvedValue([
    { id: 2, name: "covid_healthcare_workers", posts: 812430, comparisons: [] },
  ]);
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/topics/new"]}>
          <Routes>
            <Route path="projects/:projectId/topics/new" element={<RunTopicModelingPage />} />
            <Route path="projects/:projectId/runs" element={<h1>Runs</h1>} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );

  await userEvent.click(await screen.findByRole("combobox", { name: "Dataset" }));
  await userEvent.click(
    screen.getByRole("option", { name: "covid_healthcare_workers · 812,430 posts" }),
  );
  expect(screen.getByText("About 3 hours")).toBeTruthy();
  await userEvent.click(screen.getByRole("combobox", { name: "Number of topics" }));
  await userEvent.click(screen.getByRole("option", { name: "20" }));
  await userEvent.click(screen.getByRole("button", { name: "Start run" }));

  expect(startTopicRun).toHaveBeenCalledWith(1, {
    datasetId: 2,
    minTopicSize: 50,
    topicCount: 20,
    seed: 42,
    removeStopWords: true,
  });
  expect(await screen.findByRole("heading", { name: "Runs" })).toBeTruthy();
});

test("the minimum topic size must be a whole number of 2 or more", async () => {
  vi.mocked(listTopicDatasets).mockResolvedValue([]);
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/topics/new"]}>
          <Routes>
            <Route path="projects/:projectId/topics/new" element={<RunTopicModelingPage />} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
  const size = await screen.findByLabelText("Minimum topic size");

  await userEvent.clear(size);
  await userEvent.type(size, "1");

  expect(screen.getByText("Enter a whole number of 2 or more.")).toBeTruthy();
});
