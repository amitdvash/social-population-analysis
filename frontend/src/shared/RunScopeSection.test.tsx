import { ThemeProvider } from "@mui/material/styles";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, test } from "vitest";

import { fakeApi, type FakeRoutes } from "../api/fakeApi";
import { theme } from "../design-system/theme";
import { TestQueryProvider } from "../test/TestQueryProvider";
import type { DatasetOut } from "./datasets";
import { WHOLE_DATASET, type PostScope, type RunScope, type SelectionCount } from "./runScope";
import { RunScopeSection } from "./RunScopeSection";
import { useRunScope } from "./useRunScope";

const POST_SCOPE = "GET /api/projects/1/datasets/2/post-scope";
const COUNT = "POST /api/projects/1/datasets/2/selection-count";

const covid: DatasetOut = {
  id: 2,
  project_id: 1,
  name: "covid_healthcare_workers",
  uploaded_by: { user_id: 1, full_name: "Omri" },
  created_at: "2026-12-05T10:00:00Z",
  report: {
    authors_read: 4200,
    authors_kept: 4125,
    posts_read: 812430,
    posts_kept: 812430,
    rejected_authors: {},
    rejected_posts: {},
    population_counts: { Doctors: 2310, Nurses: 1810 },
    authors_without_population: 5,
  },
};
const postScope: PostScope = {
  first_post_day: "2020-03-01",
  last_post_day: "2021-12-31",
  languages: [
    { language: "en", posts: 600000 },
    { language: "he", posts: 212000 },
  ],
};
const everyPost: SelectionCount = {
  authors: 4125,
  posts: 812430,
  populations: [
    { population: "Doctors", authors: 2310, posts: 500000 },
    { population: "Nurses", authors: 1810, posts: 312000 },
    { population: null, authors: 5, posts: 430 },
  ],
};

/** A run form of no module in particular: the section, and what its run would send. */
function AnyRunForm({ dataset }: { dataset: DatasetOut }) {
  const [scope, setScope] = useState<RunScope>(WHOLE_DATASET);
  const { params } = useRunScope(dataset, scope);
  return (
    <>
      <RunScopeSection dataset={dataset} value={scope} onChange={setScope} />
      <output aria-label="Run params">{params === null ? "none" : JSON.stringify(params)}</output>
    </>
  );
}

function renderForm(routes: FakeRoutes = {}, dataset: DatasetOut = covid) {
  const requests = fakeApi({
    [POST_SCOPE]: { status: 200, body: postScope },
    [COUNT]: { status: 200, body: everyPost },
    ...routes,
  });
  const view = render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <AnyRunForm dataset={dataset} />
      </TestQueryProvider>
    </ThemeProvider>,
  );
  return { requests, ...view };
}

// The first count waits for the dataset's days and the count's delay, more than findBy's 1 s
// on a busy test machine.
const COUNTED = { timeout: 3000 };

const runParams = () => screen.getByRole("status", { name: "Run params" }).textContent;
const countBodies = (requests: Request[]) =>
  Promise.all(
    requests
      .filter((request) => request.url.endsWith("/selection-count"))
      .map((request) => request.clone().json()),
  );
const countValue = (label: string) =>
  screen.getByText(label, { selector: "dt" }).nextElementSibling?.textContent;

async function choosePerPopulation() {
  await userEvent.click(await screen.findByRole("combobox", { name: "Authors to score" }));
  await userEvent.click(screen.getByRole("option", { name: "Choose per population" }));
}

test("any module's form can hold it: every author and post, counted by the endpoint", async () => {
  const { container } = renderForm();

  const section = screen.getByRole("region", { name: "What to analyze" });
  expect(await within(section).findByText("Matching", {}, COUNTED)).toBeTruthy();
  expect(countValue("Matching")).toBe("4,125 authors · 812,430 posts");
  expect(countValue("Doctors")).toBe("2,310 authors · 500,000 posts");
  expect(countValue("No population")).toBe("5 authors · 430 posts");
  expect(within(section).getByRole("group", { name: "From" }).querySelector("input")?.value).toBe(
    "01 Mar 2020",
  );
  expect(within(section).getByRole("group", { name: "To" }).querySelector("input")?.value).toBe(
    "31 Dec 2021",
  );
  // Every author and every post: nothing to send.
  expect(runParams()).toBe("{}");
  expect(container.textContent).not.toMatch(/emotion/i);
});

test("dates and languages are counted and sent, and the counts shown are the endpoint's", async () => {
  const english = {
    authors: 3000,
    posts: 410000,
    populations: [
      { population: "Doctors", authors: 1700, posts: 260000 },
      { population: "Nurses", authors: 1300, posts: 150000 },
    ],
  };
  const { requests } = renderForm({ [COUNT]: { status: 200, body: english } });
  await screen.findByText("Matching", {}, COUNTED);

  fireEvent.change(screen.getByRole("group", { name: "From" }).querySelector("input")!, {
    target: { value: "01 Jan 2021" },
  });
  await userEvent.click(screen.getByRole("combobox", { name: "Languages" }));
  await userEvent.click(screen.getByRole("option", { name: "en · 600,000 posts" }));
  await userEvent.keyboard("{Escape}");

  const filters = [
    { kind: "date_range", first_day: "2021-01-01" },
    { kind: "languages", languages: ["en"] },
  ];
  await waitFor(() => expect(runParams()).toBe(JSON.stringify({ post_filters: filters })), COUNTED);
  expect((await countBodies(requests)).at(-1)).toEqual({ post_filters: filters });
  expect(countValue("Matching")).toBe("3,000 authors · 410,000 posts");
  expect(countValue("Nurses")).toBe("1,300 authors · 150,000 posts");
});

test("a dataset that did not map languages has no Languages field", async () => {
  renderForm({ [POST_SCOPE]: { status: 200, body: { ...postScope, languages: null } } });

  expect(await screen.findByText("Matching", {}, COUNTED)).toBeTruthy();
  expect(screen.queryByRole("combobox", { name: "Languages" })).toBeNull();
});

test("chosen populations are counted by name, and a sample shows its size and is sent", async () => {
  const doctors = {
    authors: 2310,
    posts: 500000,
    populations: [{ population: "Doctors", authors: 2310, posts: 500000 }],
  };
  const { requests } = renderForm({ [COUNT]: { status: 200, body: doctors } });
  await choosePerPopulation();
  await userEvent.click(screen.getByRole("checkbox", { name: "Nurses · 1,810 authors" }));
  await userEvent.click(screen.getByRole("checkbox", { name: "No population · 5 authors" }));
  await userEvent.type(screen.getByRole("spinbutton", { name: "How many of Doctors" }), "20");
  await userEvent.type(screen.getByRole("spinbutton", { name: "Sample seed (optional)" }), "7");

  await waitFor(
    () =>
      expect(runParams()).toBe(
        JSON.stringify({ populations: [{ population: "Doctors", authors: 20 }], sample_seed: 7 }),
      ),
    COUNTED,
  );
  // The count takes names only: it counts before sampling.
  expect((await countBodies(requests)).at(-1)).toEqual({ populations: ["Doctors"] });
  expect(countValue("Doctors")).toBe("2,310 authors · 500,000 posts · a sample of 20 authors");
  expect(screen.getByText(/A sample's posts are known only when the run starts/)).toBeTruthy();
});

test("a sample larger than the authors with a matching post is an error next to its field", async () => {
  const fewer = {
    authors: 1200,
    posts: 90000,
    populations: [{ population: "Doctors", authors: 1200, posts: 90000 }],
  };
  renderForm({ [COUNT]: { status: 200, body: fewer } });
  await choosePerPopulation();
  await userEvent.click(screen.getByRole("checkbox", { name: "Nurses · 1,810 authors" }));
  await userEvent.click(screen.getByRole("checkbox", { name: "No population · 5 authors" }));
  await userEvent.type(screen.getByRole("spinbutton", { name: "How many of Doctors" }), "1500");

  expect(
    await screen.findByText(
      "Only 1,200 of these authors have a post that matches. Enter at most 1,200.",
      {},
      COUNTED,
    ),
  ).toBeTruthy();
  expect(runParams()).toBe("none");
});

test("no population chosen says why, shows no count and sends nothing", async () => {
  renderForm();
  await screen.findByText("Matching", {}, COUNTED);
  await choosePerPopulation();
  for (const name of [
    "Doctors · 2,310 authors",
    "Nurses · 1,810 authors",
    "No population · 5 authors",
  ]) {
    await userEvent.click(screen.getByRole("checkbox", { name }));
  }

  expect(screen.getByText("Choose at least one population to analyze.")).toBeTruthy();
  expect(screen.queryByText("Matching")).toBeNull();
  expect(runParams()).toBe("none");
});

test("a choice no post matches says why and sends nothing", async () => {
  renderForm({ [COUNT]: { status: 200, body: { authors: 0, posts: 0, populations: [] } } });

  expect(
    await screen.findByText(
      "No posts match this choice. Choose other populations, dates or languages.",
      {},
      COUNTED,
    ),
  ).toBeTruthy();
  expect(countValue("Matching")).toBe("0 authors · 0 posts");
  expect(runParams()).toBe("none");
});

test("when the dataset's dates or the count don't load, it says so and offers to retry", async () => {
  renderForm({ [POST_SCOPE]: { status: 500 } });

  expect(
    await screen.findByText(/The dataset's dates and languages didn't load/, {}, COUNTED),
  ).toBeTruthy();
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  expect(runParams()).toBe("none");
});

test("a count that fails says so and offers to retry", async () => {
  renderForm({ [COUNT]: { status: 500 } });

  // Together: the section and the form each ask for the count after their own delay. If the first
  // request fails before the second starts, the error gives way to loading for a moment.
  await waitFor(() => {
    expect(screen.getByText(/The matching authors and posts weren't counted/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  }, COUNTED);
  expect(runParams()).toBe("none");
});

test("another dataset is counted only with its own choice", async () => {
  const unnamed: DatasetOut = {
    ...covid,
    id: 3,
    report: { ...covid.report, population_counts: null, authors_without_population: null },
  };
  const unnamedCount = {
    authors: 905,
    posts: 41000,
    populations: [{ population: null, authors: 905, posts: 41000 }],
  };
  const requests = fakeApi({
    [POST_SCOPE]: { status: 200, body: postScope },
    [COUNT]: { status: 200, body: everyPost },
    "GET /api/projects/1/datasets/3/post-scope": { status: 200, body: postScope },
    "POST /api/projects/1/datasets/3/selection-count": { status: 200, body: unnamedCount },
  });
  function SwitchingForm() {
    const [dataset, setDataset] = useState(covid);
    const [scope, setScope] = useState<RunScope>(WHOLE_DATASET);
    return (
      <>
        <button
          onClick={() => {
            setDataset(unnamed);
            setScope(WHOLE_DATASET);
          }}
        >
          Other dataset
        </button>
        <RunScopeSection dataset={dataset} value={scope} onChange={setScope} />
      </>
    );
  }
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <SwitchingForm />
      </TestQueryProvider>
    </ThemeProvider>,
  );
  await choosePerPopulation();
  await userEvent.click(screen.getByRole("checkbox", { name: "Nurses · 1,810 authors" }));
  await waitFor(
    async () =>
      expect((await countBodies(requests)).at(-1)).toEqual({ populations: ["Doctors", null] }),
    COUNTED,
  );

  await userEvent.click(screen.getByRole("button", { name: "Other dataset" }));

  expect(await screen.findByText("905 authors · 41,000 posts", {}, COUNTED)).toBeTruthy();
  const datasetThree = requests.filter((request) =>
    request.url.endsWith("/datasets/3/selection-count"),
  );
  expect(await Promise.all(datasetThree.map((request) => request.clone().json()))).toEqual([{}]);
});
