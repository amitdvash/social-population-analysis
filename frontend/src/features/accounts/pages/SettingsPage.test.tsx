import { ThemeProvider } from "@mui/material/styles";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, expect, test } from "vitest";

import { aProfile, fakeApi, type FakeRoutes } from "../../../api/fakeApi";
import { ToastProvider } from "../../../design-system";
import { theme } from "../../../design-system/theme";
import { TestQueryProvider } from "../../../test/TestQueryProvider";
import { aProviderModel, readModels } from "../../../shared/llmModelsTestData";
import type { LlmUsage } from "../../../shared/llmUsage";
import type { LlmKey } from "../api";
import { useSession } from "../session";
import { SessionProvider } from "../SessionProvider";
import { SettingsPage } from "./SettingsPage";

// The route guard opens Settings only after the session has loaded.
function AfterLogin({ children }: { children: React.ReactNode }) {
  return useSession().session.status === "loggedIn" ? children : null;
}

function renderPage(address = "/settings") {
  return render(
    <ThemeProvider theme={theme}>
      <TestQueryProvider>
        <ToastProvider>
          <SessionProvider>
            <AfterLogin>
              <MemoryRouter initialEntries={[address]}>
                <SettingsPage />
              </MemoryRouter>
            </AfterLogin>
          </SessionProvider>
        </ToastProvider>
      </TestQueryProvider>
    </ThemeProvider>,
  );
}

const loggedIn: FakeRoutes = {
  "GET /api/auth/me": { status: 200, body: aProfile({ role: "user" }) },
};

function failChangePassword(code: string, message: string) {
  fakeApi({
    ...loggedIn,
    "POST /api/auth/change-password": { status: 400, body: { code, message } },
  });
}

async function submitPassword(current: string, next: string) {
  await userEvent.click(await screen.findByRole("tab", { name: "Password" }));
  await userEvent.type(screen.getByLabelText("Current password"), current);
  await userEvent.type(screen.getByLabelText("New password"), next);
  await userEvent.type(screen.getByLabelText("Repeat the new password"), next);
  await userEvent.click(screen.getByRole("button", { name: "Change password" }));
}

beforeEach(() => {
  fakeApi(loggedIn);
});

test("the Profile tab shows the user's name, email and role", async () => {
  renderPage();

  expect(await screen.findByText("omri.h@example.com")).toBeTruthy();
  expect(screen.getByText("User")).toBeTruthy();
});

test("changing the password checks the new one and says when it's done", async () => {
  const requests = fakeApi({ ...loggedIn, "POST /api/auth/change-password": { status: 204 } });
  renderPage();
  await userEvent.click(await screen.findByRole("tab", { name: "Password" }));

  await userEvent.type(screen.getByLabelText("New password"), "short");
  expect(screen.getByText("Use at least 10 characters.")).toBeTruthy();
  await userEvent.clear(screen.getByLabelText("New password"));
  await submitPassword("old-password", "a-long-new-password");

  expect(await screen.findByText("Your password is changed.")).toBeTruthy();
  expect(await requests.at(-1)?.json()).toEqual({
    current_password: "old-password",
    new_password: "a-long-new-password",
  });
});

test("a new password with non-English characters is flagged while typing and cannot be submitted", async () => {
  const requests = fakeApi({ ...loggedIn, "POST /api/auth/change-password": { status: 204 } });
  renderPage();
  await userEvent.click(await screen.findByRole("tab", { name: "Password" }));

  await userEvent.type(screen.getByLabelText("Current password"), "old-password");
  await userEvent.type(screen.getByLabelText("New password"), "סיסמה-ארוכה-בעברית");
  await userEvent.type(screen.getByLabelText("Repeat the new password"), "סיסמה-ארוכה-בעברית");

  expect(
    screen.getByText(
      "Use English letters, numbers and symbols only. Check that your keyboard is set to English.",
    ),
  ).toBeTruthy();
  const button = screen.getByRole("button", { name: "Change password" });
  expect((button as HTMLButtonElement).disabled).toBe(true);
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(0);
});

test("a wrong current password shows the API's message", async () => {
  failChangePassword("wrong_password", "The current password is incorrect.");
  renderPage();

  await submitPassword("wrong-password", "a-long-new-password");

  expect(await screen.findByText("The current password is incorrect.")).toBeTruthy();
});

test("a new password the API rejects shows the API's reason", async () => {
  failChangePassword("invalid_password", "The password must not contain your email.");
  renderPage();

  await submitPassword("old-password", "omri.h@example.com-password");

  expect(await screen.findByText("The password must not contain your email.")).toBeTruthy();
});

const alpha: LlmKey = { provider: "alpha", label: "Alpha", masked_key: null };
const beta: LlmKey = { provider: "beta", label: "Beta", masked_key: "••••77b2" };

/** Answers the list with `llmKeys`, and the other calls with `routes`. */
async function openLlmAccount(llmKeys: LlmKey[], routes: FakeRoutes = {}) {
  const requests = fakeApi({
    ...loggedIn,
    "GET /api/llm-keys": { status: 200, body: llmKeys },
    "GET /api/llm-models": { status: 200, body: [] },
    ...routes,
  });
  renderPage();
  await userEvent.click(await screen.findByRole("tab", { name: "LLM account" }));
  return requests;
}

async function chooseProvider(label: string) {
  await userEvent.click(await screen.findByRole("combobox", { name: "Provider" }));
  await userEvent.click(screen.getByRole("option", { name: label }));
}

test("without a provider that needs a key, the LLM account tab says that none is needed", async () => {
  await openLlmAccount([]);

  expect(await screen.findByText("No API key needed")).toBeTruthy();
  expect(screen.queryByLabelText("API key")).toBeNull();
});

test("a link can open the LLM account tab", async () => {
  fakeApi({ ...loggedIn, "GET /api/llm-keys": { status: 200, body: [alpha] } });

  renderPage("/settings?tab=llm-account");

  expect(await screen.findByLabelText("API key")).toBeTruthy();
  expect(screen.getByRole("tab", { name: "LLM account" }).getAttribute("aria-selected")).toBe(
    "true",
  );
});

test("saving a key sends it once, shows only its end and empties the field", async () => {
  const requests = await openLlmAccount([alpha], {
    "PUT /api/llm-keys/alpha": { status: 200, body: { ...alpha, masked_key: "••••3f9a" } },
  });
  expect(await screen.findByText(/may store them or train on them/)).toBeTruthy();
  expect(screen.getByText(/require ZDR.*popular models then stop working/)).toBeTruthy();
  expect(screen.getByText(/keep default plugins off, web search above all/)).toBeTruthy();
  expect(screen.getByText(/can turn on Zero Data Retention in its data controls/)).toBeTruthy();
  expect(screen.queryByText("Danger zone")).toBeNull();

  await userEvent.type(screen.getByLabelText("API key"), " sk-alpha-3f9a ");
  await userEvent.click(screen.getByRole("button", { name: "Save key" }));

  expect(await screen.findByText("Key saved: ••••3f9a")).toBeTruthy();
  expect((screen.getByLabelText("API key") as HTMLInputElement).value).toBe("");
  expect(screen.getByRole("button", { name: "Replace key" })).toBeTruthy();
  const saves = requests.filter((request) => request.method === "PUT");
  expect(await Promise.all(saves.map((request) => request.json()))).toEqual([
    { api_key: "sk-alpha-3f9a" },
  ]);
});

test("a key the API refuses shows the API's reason", async () => {
  await openLlmAccount([alpha], {
    "PUT /api/llm-keys/alpha": {
      status: 400,
      body: { code: "invalid_llm_key", message: "The API key must be without spaces." },
    },
  });

  await userEvent.type(await screen.findByLabelText("API key"), "two words");
  await userEvent.click(screen.getByRole("button", { name: "Save key" }));

  expect(await screen.findByText("The API key must be without spaces.")).toBeTruthy();
});

test("each provider has its own key, and choosing another one empties the field", async () => {
  await openLlmAccount([alpha, beta]);
  await userEvent.type(await screen.findByLabelText("API key"), "sk-for-alpha");

  await chooseProvider("Beta");

  expect(screen.getByText("Key saved: ••••77b2")).toBeTruthy();
  expect((screen.getByLabelText("API key") as HTMLInputElement).value).toBe("");
});

test("Remove key asks first, and removes only the chosen provider's key", async () => {
  const requests = await openLlmAccount([{ ...alpha, masked_key: "••••3f9a" }, beta], {
    "DELETE /api/llm-keys/beta": { status: 204 },
  });
  await chooseProvider("Beta");

  await userEvent.click(screen.getByRole("button", { name: "Remove key" }));
  const dialog = screen.getByRole("dialog", { name: "Remove your Beta API key?" });
  expect(
    within(dialog).getByText(/Runs that use this key stop before their next author/),
  ).toBeTruthy();
  expect(requests.some((request) => request.method === "DELETE")).toBe(false);
  await userEvent.click(within(dialog).getByRole("button", { name: "Remove key" }));

  await waitFor(() => expect(screen.queryByText(/Key saved/)).toBeNull());
  await chooseProvider("Alpha");
  expect(screen.getByText("Key saved: ••••3f9a")).toBeTruthy();
});

test("a key that couldn't be removed stays, and the dialog says why", async () => {
  await openLlmAccount([beta], {
    "DELETE /api/llm-keys/beta": {
      status: 500,
      body: { code: "internal_error", message: "Something went wrong." },
    },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Remove key" }));
  const dialog = screen.getByRole("dialog", { name: "Remove your Beta API key?" });
  await userEvent.click(within(dialog).getByRole("button", { name: "Remove key" }));

  expect(await within(dialog).findByText("Something went wrong.")).toBeTruthy();
  expect(screen.getByText("Key saved: ••••77b2")).toBeTruthy();
});

const betaUsage = (remaining: number): LlmUsage => ({
  models: [
    { model: "beta/a", label: "Model A" },
    { model: "beta/b", label: "Model B" },
    { model: "beta/c", label: "Model C" },
  ],
  quotas: [
    {
      models: ["beta/a", "beta/b"],
      unit: "daily_requests",
      limit: 50,
      remaining,
      resets_at: "2031-05-10T12:00:00Z",
      read_at: null,
    },
  ],
  is_paid: false,
});

const valueOf = async (label: string) =>
  (await screen.findByText(label, { selector: "dt" })).nextElementSibling?.textContent;

test("a saved key's provider shows what is left, when it is back, and the kind of account", async () => {
  const requests = await openLlmAccount([alpha, beta], {
    "GET /api/llm-keys/beta/usage": { status: 200, body: betaUsage(37) },
  });
  await screen.findByLabelText("API key");
  // Alpha has no key, so there is nothing to ask.
  expect(screen.queryByText(/^Left on your/)).toBeNull();
  await chooseProvider("Beta");

  expect(await screen.findByText("Left on your Beta account")).toBeTruthy();
  expect(await valueOf("Account")).toBe("Free");
  expect(await valueOf("Model A, Model B")).toMatch(
    /^37 of 50 requests left today, back to 50 by 10 May 2031, \d\d:\d\d$/,
  );
  expect(await valueOf("Model C")).toBe("How much is left is unknown until Beta reports it.");
  expect(requests.some(({ url }) => url.includes("/alpha/usage"))).toBe(false);
});

test("a provider that rejects the key says so, and a new key asks it again", async () => {
  let isSaved = false;
  await openLlmAccount([beta], {
    "PUT /api/llm-keys/beta": () => {
      isSaved = true;
      return { status: 200, body: { ...beta, masked_key: "••••3f9a" } };
    },
    "GET /api/llm-keys/beta/usage": () =>
      isSaved
        ? { status: 200, body: betaUsage(12) }
        : { status: 409, body: { code: "llm_key_rejected", message: "Rejected." } },
  });
  expect(await screen.findByText(/^Beta rejected your API key\./)).toBeTruthy();

  await userEvent.type(screen.getByLabelText("API key"), "sk-beta-3f9a");
  await userEvent.click(screen.getByRole("button", { name: "Replace key" }));

  expect(await valueOf("Model A, Model B")).toContain("12 of 50 requests left today");
  expect(screen.queryByText(/rejected your API key/)).toBeNull();
});

test("a provider that is down leaves the rest of the tab as it is", async () => {
  await openLlmAccount([beta], {
    "GET /api/llm-keys/beta/usage": {
      status: 502,
      body: { code: "llm_request_failed", message: "Beta could not be reached." },
    },
  });

  expect(
    await screen.findByText("How much is left is unknown now: it could not be read from Beta."),
  ).toBeTruthy();
  expect(screen.getByRole("button", { name: "Replace key" })).toBeTruthy();
});

test("a used-up limit is marked in Settings", async () => {
  await openLlmAccount([beta], {
    "GET /api/llm-keys/beta/usage": { status: 200, body: betaUsage(0) },
  });

  expect(
    await screen.findByText("Nothing is left for Model A, Model B on your Beta account."),
  ).toBeTruthy();
  expect(await valueOf("Model A, Model B")).toContain("0 of 50 requests left today");
});

const betaModels = readModels(
  aProviderModel({
    model: "beta/a",
    label: "Model A",
    is_tested: true,
    is_default: true,
    is_on: true,
  }),
  aProviderModel({ model: "beta/gone", label: "Model Gone", is_on: true }),
  aProviderModel(),
  aProviderModel({ model: "maker/opal:free", label: "Maker: Opal", price: "free" }),
);
// The provider's list no longer has it.
Object.assign(betaModels.models[1], {
  input_price: null,
  output_price: null,
  context_tokens: null,
});

const BETA_MODELS = "GET /api/llm-models/beta";

async function modelGroup(title: string) {
  const group = await screen.findByRole("region", { name: title });
  return within(group)
    .queryAllByRole("listitem")
    .map((row) => row.textContent);
}

test("a provider's models are in three groups, each with its price", async () => {
  // A list that needs no key shows before one is saved.
  await openLlmAccount([{ ...beta, masked_key: null }], {
    [BETA_MODELS]: { status: 200, body: betaModels },
  });

  expect(await modelGroup("On from the start")).toEqual(["Model A$2.00 / $10.00Turn off"]);
  expect(await modelGroup("Turned on by you")).toEqual(["Model GoneNot available nowTurn off"]);
  expect(await modelGroup("More models")).toEqual([
    "Maker: Quartz 30B$2.00 / $10.00Turn on",
    "Maker: OpalFreeTurn on",
  ]);
});

test("pointing at a model shows its price, its context and that it was not tested", async () => {
  await openLlmAccount([beta], { [BETA_MODELS]: { status: 200, body: betaModels } });
  const row = await screen.findByRole("button", { name: /^Maker: Quartz 30B/ });
  expect(screen.queryByRole("tooltip")).toBeNull();

  await userEvent.hover(row);

  const details = within(await screen.findByRole("tooltip"));
  expect(details.getByText("$2.00 per million tokens")).toBeTruthy();
  expect(details.getByText("$10.00 per million tokens")).toBeTruthy();
  expect(details.getByText("131,072 tokens")).toBeTruthy();
  expect(details.getByText(/^Not tested: it may not return the format/)).toBeTruthy();
});

test("the details of a model open from the keyboard too, and say why it is not available", async () => {
  await openLlmAccount([beta], { [BETA_MODELS]: { status: 200, body: betaModels } });
  await userEvent.click(await screen.findByLabelText("Search models"));

  // Back from the search: the button of the model that is on, and then the model itself.
  await userEvent.tab({ shift: true });
  await userEvent.tab({ shift: true });

  expect((await screen.findByRole("tooltip")).textContent).toContain(
    "The provider does not offer it now",
  );
  await userEvent.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("tooltip")).toBeNull());
});

test("searching finds models by words of their name and price", async () => {
  await openLlmAccount([beta], { [BETA_MODELS]: { status: 200, body: betaModels } });

  await userEvent.type(await screen.findByLabelText("Search models"), "maker FREE");

  expect(await modelGroup("More models")).toHaveLength(1);
  expect(screen.getByText("1 model")).toBeTruthy();
  // The models that are on stay in view.
  expect(await modelGroup("On from the start")).toHaveLength(1);
});

test("a long list shows its start and says how many there are", async () => {
  const many = Array.from({ length: 137 }, (_, index) =>
    aProviderModel({ model: `maker/m${index}`, label: `Model ${index}` }),
  );
  await openLlmAccount([beta], { [BETA_MODELS]: { status: 200, body: readModels(...many) } });

  expect(await modelGroup("More models")).toHaveLength(10);
  expect(screen.getByText("Showing 10 of 137 models. Search to find the others.")).toBeTruthy();
});

test("turning a model on and off moves it between the groups", async () => {
  const model = aProviderModel();
  const requests = await openLlmAccount([beta], {
    [BETA_MODELS]: () => ({ status: 200, body: readModels(model) }),
    "POST /api/llm-models": () => {
      model.is_on = true;
      return { status: 204 };
    },
    "DELETE /api/llm-models": () => {
      model.is_on = false;
      return { status: 204 };
    },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Turn on Maker: Quartz 30B" }));
  await userEvent.click(await screen.findByRole("button", { name: "Turn off Maker: Quartz 30B" }));

  expect(await screen.findByRole("button", { name: "Turn on Maker: Quartz 30B" })).toBeTruthy();
  expect(screen.getByText("None yet. Turn one on below.")).toBeTruthy();
  const post = requests.find(({ method }) => method === "POST");
  expect(await post?.json()).toEqual({ provider: "beta", model: "maker/quartz-30b:v1" });
  const remove = requests.find(({ method }) => method === "DELETE");
  expect(new URL(remove?.url ?? "").searchParams.get("model")).toBe("maker/quartz-30b:v1");
});

test("a model that could not be turned on says why", async () => {
  await openLlmAccount([beta], {
    [BETA_MODELS]: { status: 200, body: readModels(aProviderModel()) },
    "POST /api/llm-models": {
      status: 422,
      body: { code: "llm_model_not_offered", message: "Beta does not offer this model." },
    },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Turn on Maker: Quartz 30B" }));

  expect(await screen.findByText("Beta does not offer this model.")).toBeTruthy();
  expect(await modelGroup("Turned on by you")).toEqual([]);
});

test("a provider whose list can't be read keeps the models that are on, and says why", async () => {
  await openLlmAccount([beta], {
    [BETA_MODELS]: {
      status: 200,
      body: {
        models: betaModels.models.slice(0, 2),
        unavailable_code: "not_ready",
        unavailable_reason: "Beta could not be reached.",
      },
    },
  });

  expect(await screen.findByText("Beta could not be reached.")).toBeTruthy();
  expect(await modelGroup("On from the start")).toHaveLength(1);
  // Nothing is known of whether it is still offered.
  expect(await modelGroup("Turned on by you")).toEqual(["Model GonePaidTurn off"]);
  expect(screen.queryByLabelText("Search models")).toBeNull();
});

test("a model that is on from the start can be turned off, and on again", async () => {
  const model = aProviderModel({ label: "Model A", is_default: true, is_on: true });
  const requests = await openLlmAccount([beta], {
    [BETA_MODELS]: () => ({ status: 200, body: readModels(model) }),
    "DELETE /api/llm-models": () => {
      model.is_on = false;
      return { status: 204 };
    },
    "POST /api/llm-models": () => {
      model.is_on = true;
      return { status: 204 };
    },
  });

  await userEvent.click(await screen.findByRole("button", { name: "Turn off Model A" }));

  const turnOn = await screen.findByRole("button", { name: "Turn on Model A" });
  expect(await modelGroup("Turned off by you")).toHaveLength(1);
  expect(await modelGroup("On from the start")).toEqual([]);
  // It has a group of its own, so the long list does not repeat it.
  expect(await modelGroup("More models")).toEqual([]);
  const remove = requests.find(({ method }) => method === "DELETE");
  expect(new URL(remove?.url ?? "").searchParams.get("provider")).toBe("beta");

  await userEvent.click(turnOn);

  expect(await screen.findByRole("button", { name: "Turn off Model A" })).toBeTruthy();
  expect(screen.queryByRole("region", { name: "Turned off by you" })).toBeNull();
});

test("the models on our own server can be turned off too, also without an outside provider", async () => {
  const local = aProviderModel({
    model: "quartz:8b",
    label: "Quartz 8B (local)",
    price: "free",
    is_tested: true,
    is_default: true,
    is_on: true,
    input_price: null,
    output_price: null,
    context_tokens: null,
  });
  await openLlmAccount([], {
    "GET /api/llm-models": {
      status: 200,
      body: [
        { provider: "local", label: "Local", sends_posts_out: false },
        // An outside provider that needs no key of the user's is still not our own server.
        { provider: "keyless", label: "Keyless", sends_posts_out: true },
      ],
    },
    "GET /api/llm-models/local": { status: 200, body: readModels(local) },
  });

  expect(await screen.findAllByText("Models on our own server")).toHaveLength(1);
  expect(await modelGroup("On from the start")).toEqual(["Quartz 8B (local)FreeTurn off"]);
  // There is no list of more models to search.
  expect(screen.queryByLabelText("Search models")).toBeNull();
});

test("when the models on our own server do not load, the tab says so and can try again", async () => {
  await openLlmAccount([], { "GET /api/llm-models": { status: 500, body: {} } });

  expect(await screen.findByText(/The models on our own server didn't load/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});

test("a limit that covers many models names only the first", async () => {
  const names = ["A", "B", "C", "D"].map((name) => ({ model: name, label: `Model ${name}` }));
  const usage = betaUsage(37);
  await openLlmAccount([beta], {
    "GET /api/llm-keys/beta/usage": {
      status: 200,
      body: {
        ...usage,
        models: names,
        quotas: [{ ...usage.quotas[0], models: names.map(({ model }) => model) }],
      },
    },
  });

  expect(await screen.findByText("Model A and 3 more")).toBeTruthy();
});
