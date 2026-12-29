import { ThemeProvider } from "@mui/material/styles";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, test } from "vitest";

import { fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import type { ModelList, RunChoices } from "../api";
import { RunQuestionnairePage } from "../pages/RunQuestionnairePage";
import { addedModel, choicesRoutes, freeModel, localModel, modelList } from "../testData";

type Model = RunChoices["models"][number];

const ADDED = "/api/questionnaires/added-models";

/** Opens the dialog from the run form, which shares its model list with it. */
async function openDialog(
  {
    models = [localModel, freeModel],
    lists = [modelList],
  }: { models?: Model[]; lists?: ModelList[] },
  routes: FakeRoutes = {},
) {
  const requests = fakeApi({
    ...choicesRoutes,
    "GET /api/questionnaires/models": () => ({ status: 200, body: models }),
    "GET /api/questionnaires/run-limits": {
      status: 200,
      body: { default_posts_per_author: 20, max_posts_per_author: 80, can_add_models: true },
    },
    "GET /api/questionnaires/addable-models": { status: 200, body: lists },
    "GET /api/llm-keys/openrouter/usage": { status: 200, body: { is_paid: true, quotas: [] } },
    ...routes,
  });
  render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <MemoryRouter initialEntries={["/projects/1/questionnaires/new"]}>
          <Routes>
            <Route
              path="projects/:projectId/questionnaires/new"
              element={<RunQuestionnairePage />}
            />
          </Routes>
        </MemoryRouter>
      </TestQueryProvider>
    </ThemeProvider>,
  );
  await userEvent.click(await screen.findByRole("button", { name: "Add a model" }));
  const dialog = within(await screen.findByRole("dialog", { name: "Add a model" }));
  await dialog.findByRole("list", { name: "Models" });
  return { dialog, requests };
}

const rowsOf = (dialog: ReturnType<typeof within>) =>
  within(dialog.getByRole("list", { name: "Models" }))
    .queryAllByRole("listitem")
    .map((row) => row.textContent);

test("shows the user's models, then the recommended ones, then the rest, each with its details", async () => {
  const { dialog } = await openDialog({ models: [localModel, freeModel, addedModel] });

  expect(rowsOf(dialog)).toEqual([
    "Maker: Quartz 30B · Not testedOpenRouter · paid, from $0.10 in and $0.40 out per million tokens · context of 131,072 tokensRemove",
    "GLM 5.3 · RecommendedOpenRouter · freeOpenRouter does not offer this model now, or not in a form a run can use.",
    "Maker: Opal 8B (free) · Not testedOpenRouter · free · context of 65,536 tokensAdd",
  ]);
  expect(dialog.getByText(/may not return the format a run needs.*quality.*unknown/)).toBeTruthy();
});

test("an added model joins the form's list, marked as not tested, and is not chosen by itself", async () => {
  const models = [localModel, freeModel];
  const { dialog, requests } = await openDialog(
    { models },
    {
      [`POST ${ADDED}`]: () => {
        models.push(addedModel);
        return { status: 204 };
      },
    },
  );

  await userEvent.click(dialog.getByRole("button", { name: "Add Maker: Quartz 30B (OpenRouter)" }));
  await dialog.findByRole("button", { name: "Remove Maker: Quartz 30B (OpenRouter)" });
  await userEvent.click(dialog.getByRole("button", { name: "Close" }));

  const post = requests.find((request) => request.method === "POST");
  expect(await post?.json()).toEqual({ provider: "openrouter", model: "maker/quartz-30b:v1" });
  const field = await screen.findByRole("combobox", { name: "LLM" });
  expect(field.textContent).toBe("Llama 3.1 8B (local)");
  await userEvent.click(field);
  await userEvent.click(
    screen.getByRole("option", { name: "Maker: Quartz 30B · OpenRouter · paid · not tested" }),
  );
  expect(screen.getByText(/This model is not tested/)).toBeTruthy();
});

test("a removed model leaves the list, by its full name", async () => {
  const models = [localModel, addedModel];
  const { dialog, requests } = await openDialog(
    { models, lists: [{ ...modelList, models: [] }] },
    {
      [`DELETE ${ADDED}`]: () => {
        models.pop();
        return { status: 204 };
      },
    },
  );
  expect(dialog.getByText(/OpenRouter does not offer this model now/)).toBeTruthy();

  await userEvent.click(dialog.getByRole("button", { name: /^Remove Maker/ }));

  await dialog.findByText("No model matches. Try another word.");
  const request = requests.find(({ method }) => method === "DELETE");
  expect(new URL(request?.url ?? "").searchParams.get("model")).toBe("maker/quartz-30b:v1");
});

test("the search takes words of the name, the provider and the price", async () => {
  const { dialog } = await openDialog({ models: [localModel] });

  await userEvent.type(dialog.getByLabelText("Search models"), "openrouter FREE");

  expect(rowsOf(dialog)).toHaveLength(1);
  expect(dialog.getByText("Maker: Opal 8B (free)")).toBeTruthy();
  expect(dialog.getByRole("status").textContent).toBe("1 model");
});

test("a long list shows its start and says how many there are", async () => {
  const models = Array.from({ length: 137 }, (_, index) => ({
    ...modelList.models[1],
    model: `maker/m${index}`,
    label: `Model ${index}`,
  }));
  const { dialog } = await openDialog({ models: [localModel], lists: [{ ...modelList, models }] });

  expect(rowsOf(dialog)).toHaveLength(30);
  expect(dialog.getByText("Showing 30 of 137 models. Search to find the others.")).toBeTruthy();
});

test("a provider that could not be read is named, and the others still show", async () => {
  const empty = {
    provider: "groq",
    provider_label: "Groq",
    posts_policy: "Check Groq yourself.",
    models: [],
  };
  const { dialog } = await openDialog({
    lists: [
      modelList,
      { ...empty, unavailable_code: "not_ready", unavailable_reason: "Groq did not answer." },
      {
        ...empty,
        provider: "other",
        provider_label: "Other",
        posts_policy: null,
        unavailable_code: "missing_key",
        unavailable_reason: "No key.",
      },
    ],
  });

  expect(dialog.getByText("Groq did not answer.")).toBeTruthy();
  expect(dialog.getByText("OpenRouter stores no posts. Check Groq yourself.")).toBeTruthy();
  expect(dialog.getByText(/To use the models of Other, add your own API key/)).toBeTruthy();
  expect(dialog.getByText("Maker: Quartz 30B")).toBeTruthy();
});

test("a refused model shows the server's reason and stays addable", async () => {
  const message = "OpenRouter does not offer this model for questionnaires now.";
  const { dialog } = await openDialog(
    {},
    { [`POST ${ADDED}`]: { status: 422, body: { code: "llm_model_not_offered", message } } },
  );

  await userEvent.click(dialog.getByRole("button", { name: /^Add Maker: Opal/ }));

  expect(await dialog.findByText(message)).toBeTruthy();
  expect(dialog.getByRole("button", { name: /^Add Maker: Opal/ })).toBeTruthy();
});
