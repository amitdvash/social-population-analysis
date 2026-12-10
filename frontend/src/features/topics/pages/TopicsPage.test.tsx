import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../shared/TestQueryProvider";
import { getTopics, listTopicDatasets, type Topic, type TopicResults } from "../api";
import { TopicsPage } from "./TopicsPage";

vi.mock("../api");

const topic = (id: number, posts: number, shares: number[]): Topic => ({
  id,
  keywords: `keywords ${id}`,
  posts,
  shares,
  x: 0.5,
  y: 0.5,
});

const results: TopicResults = {
  topics_found: 42,
  min_topic_size: 50,
  posts_in_topics: 703118,
  posts_total: 812430,
  model: "BERTopic",
  model_note: "Sentence embeddings",
  populations: ["Doctors", "Nurses"],
  topics: [
    topic(1, 48210, [4.9, 7.1]),
    ...[2, 3, 4, 5, 6].map((id) => topic(id, 30000 - id, [1, 2])),
    topic(7, 9800, [1.3, 1.1]),
  ],
};

function renderPage() {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/topics"]}>
          <Routes>
            <Route path="projects/:projectId/topics" element={<TopicsPage />} />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

beforeEach(() => {
  vi.mocked(listTopicDatasets).mockResolvedValue([
    { id: 2, name: "covid_healthcare_workers", posts: 812430, comparisons: ["Doctors vs Nurses"] },
  ]);
  vi.mocked(getTopics).mockReset().mockResolvedValue(results);
});

test("shows the topic counts, the map and the six largest topics", async () => {
  renderPage();

  expect(await screen.findByText("86.5% · the rest are outliers")).toBeTruthy();
  expect(
    within(screen.getByRole("list", { name: "Topic map" })).getAllByRole("listitem"),
  ).toHaveLength(7);
  expect(screen.getByRole("gridcell", { name: "keywords 6" })).toBeTruthy();
  expect(screen.queryByRole("gridcell", { name: "keywords 7" })).toBeNull();
});

test("bold marks the population that writes more about a topic", async () => {
  renderPage();

  const row = (await screen.findByRole("gridcell", { name: "keywords 1" })).closest(
    "[role=row]",
  ) as HTMLElement;
  expect(within(row).getByText("7.1%").className).toContain("bodyStrong");
  expect(within(row).getByText("4.9%").className).not.toContain("bodyStrong");
});

test("a dataset without topics offers to run topic modeling", async () => {
  vi.mocked(getTopics).mockResolvedValue(null);
  renderPage();

  expect(await screen.findByText("No topics for this dataset yet")).toBeTruthy();
  expect(screen.getAllByRole("link", { name: "Run topic modeling" })[0].getAttribute("href")).toBe(
    "/projects/1/topics/new",
  );
});

test("the dataset filter shows the chosen dataset", async () => {
  renderPage();

  await userEvent.click(await screen.findByRole("combobox", { name: "Dataset" }));

  expect(screen.getByRole("option", { name: "covid_healthcare_workers" })).toBeTruthy();
});
