import TextField from "@mui/material/TextField";
import { ThemeProvider } from "@mui/material/styles";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, test, vi } from "vitest";

import { theme } from "../../theme";
import { FormWizard } from "./FormWizard";

type HarnessProps = {
  onFinish?: () => void | Promise<void>;
  onCancel?: () => void;
  describeError?: (error: unknown) => string | undefined;
};

// Like a real page: it owns the form values, the wizard only owns the current step.
function Harness({ onFinish = vi.fn(), onCancel = vi.fn(), describeError }: HarnessProps) {
  const [name, setName] = useState("");
  const steps = [
    {
      label: "Name",
      isValid: name.trim() !== "",
      content: (
        <TextField label="Dataset name" value={name} onChange={(e) => setName(e.target.value)} />
      ),
    },
    { label: "Files", isValid: true, content: <p>Choose files</p> },
  ];
  return (
    <ThemeProvider theme={theme}>
      <FormWizard
        steps={steps}
        onCancel={onCancel}
        onFinish={onFinish}
        finishLabel="Upload dataset"
        describeError={describeError}
      />
    </ThemeProvider>
  );
}

async function goToLastStep() {
  await userEvent.type(screen.getByLabelText("Dataset name"), "Depression study");
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
}

test("starts on the first step, with no Back button", () => {
  render(<Harness />);

  expect(screen.getByLabelText("Dataset name")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Back" })).toBeNull();
  expect(screen.getByText("Name").closest("[aria-current]")?.getAttribute("aria-current")).toBe(
    "step",
  );
});

test("Next stays disabled until the step is valid", async () => {
  render(<Harness />);
  const next = screen.getByRole("button", { name: "Next" }) as HTMLButtonElement;
  expect(next.disabled).toBe(true);

  await userEvent.type(screen.getByLabelText("Dataset name"), "Depression study");

  expect(next.disabled).toBe(false);
});

test("Next moves to the next step, and Back keeps what was entered", async () => {
  render(<Harness />);

  await goToLastStep();
  expect(screen.getByText("Choose files")).toBeTruthy();

  await userEvent.click(screen.getByRole("button", { name: "Back" }));
  expect((screen.getByLabelText("Dataset name") as HTMLInputElement).value).toBe(
    "Depression study",
  );
});

test("the last step's button is named after what it does and calls onFinish", async () => {
  const onFinish = vi.fn();
  render(<Harness onFinish={onFinish} />);

  await goToLastStep();
  expect(screen.queryByRole("button", { name: "Next" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Upload dataset" }));

  expect(onFinish).toHaveBeenCalledTimes(1);
});

test("while onFinish runs it shows Loading and blocks the buttons", async () => {
  let finish: () => void = () => undefined;
  const onFinish = () => new Promise<void>((resolve) => (finish = resolve));
  render(<Harness onFinish={onFinish} />);

  await goToLastStep();
  await userEvent.click(screen.getByRole("button", { name: "Upload dataset" }));

  expect(screen.getByRole("status").textContent).toBe("Loading…");
  expect(
    (screen.getByRole("button", { name: "Upload dataset" }) as HTMLButtonElement).disabled,
  ).toBe(true);
  expect((screen.getByRole("button", { name: "Cancel" }) as HTMLButtonElement).disabled).toBe(true);

  finish();
  await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
  expect(screen.getByText("Choose files")).toBeTruthy();
});

test("Cancel calls onCancel", async () => {
  const onCancel = vi.fn();
  render(<Harness onCancel={onCancel} />);

  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));

  expect(onCancel).toHaveBeenCalledTimes(1);
});

test("when onFinish fails it says so, keeps the entries, and Try again runs it again", async () => {
  const onFinish = vi
    .fn()
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce(undefined);
  render(<Harness onFinish={onFinish} />);

  await goToLastStep();
  await userEvent.click(screen.getByRole("button", { name: "Upload dataset" }));

  expect((await screen.findByRole("alert")).textContent).toContain("Nothing was saved");
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));

  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  expect(onFinish).toHaveBeenCalledTimes(2);
  expect(screen.getByText("Choose files")).toBeTruthy();
});

test("Back after a failure returns to the previous step with its entries", async () => {
  render(<Harness onFinish={() => Promise.reject(new Error("offline"))} />);

  await goToLastStep();
  await userEvent.click(screen.getByRole("button", { name: "Upload dataset" }));
  await screen.findByRole("alert");
  await userEvent.click(screen.getByRole("button", { name: "Back" }));

  expect((screen.getByLabelText("Dataset name") as HTMLInputElement).value).toBe(
    "Depression study",
  );
});

test("if the page removes a step while on the last one, the wizard shows the new last step", async () => {
  const steps = (count: number) =>
    ["One", "Two", "Three"]
      .slice(0, count)
      .map((label) => ({ label, isValid: true, content: <p>{label} content</p> }));
  const wizard = (count: number) => (
    <ThemeProvider theme={theme}>
      <FormWizard steps={steps(count)} onCancel={vi.fn()} onFinish={vi.fn()} finishLabel="Done" />
    </ThemeProvider>
  );
  const { rerender } = render(wizard(3));
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(screen.getByText("Three content")).toBeTruthy();

  rerender(wizard(2));

  expect(screen.getByText("Two content")).toBeTruthy();
});

test("a step's own state survives a failed finish", async () => {
  const onFinish = vi.fn().mockRejectedValueOnce(new Error("offline"));
  render(
    <ThemeProvider theme={theme}>
      <FormWizard
        steps={[{ label: "Notes", isValid: true, content: <input aria-label="Notes" /> }]}
        onCancel={vi.fn()}
        onFinish={onFinish}
        finishLabel="Save"
      />
    </ThemeProvider>,
  );

  await userEvent.type(screen.getByLabelText("Notes"), "keep me");
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await screen.findByRole("alert");
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));

  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  expect((screen.getByLabelText("Notes") as HTMLInputElement).value).toBe("keep me");
});

function SubmitHarness({ run }: { run: () => Promise<void> }) {
  return (
    <ThemeProvider theme={theme}>
      <FormWizard
        steps={[
          {
            label: "Map",
            isValid: true,
            content: <p>Map content</p>,
            submit: { label: "Upload", run },
          },
          { label: "Report", isValid: true, content: <p>Report content</p> },
        ]}
        onCancel={vi.fn()}
        onFinish={vi.fn()}
        finishLabel="Done"
      />
    </ThemeProvider>
  );
}

test("a step's submit names its button and runs before the next step, which can't go back", async () => {
  const run = vi.fn().mockResolvedValue(undefined);
  render(<SubmitHarness run={run} />);

  expect(screen.queryByRole("button", { name: "Next" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Upload" }));

  expect(run).toHaveBeenCalledTimes(1);
  expect(await screen.findByText("Report content")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Done" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Back" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Cancel" })).toBeNull();
});

test("when a step's submit fails it stays on that step and says nothing was saved", async () => {
  render(<SubmitHarness run={() => Promise.reject(new Error("offline"))} />);

  await userEvent.click(screen.getByRole("button", { name: "Upload" }));

  expect((await screen.findByRole("alert")).textContent).toContain("Nothing was saved");
  expect(screen.getByRole("button", { name: "Cancel" })).toBeTruthy();
  expect(screen.queryByText("Report content")).toBeNull();
});

test("a failure the page describes shows it, and nothing sends again until Back", async () => {
  const onFinish = vi.fn().mockRejectedValue(new Error("This name is taken."));
  render(
    <Harness
      onFinish={onFinish}
      describeError={(error) => (error instanceof Error ? error.message : undefined)}
    />,
  );
  await goToLastStep();

  await userEvent.click(screen.getByRole("button", { name: "Upload dataset" }));

  expect(await screen.findByText("This name is taken.")).toBeTruthy();
  expect(screen.queryByText(/Nothing was saved/)).toBeNull();
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  const upload = screen.getByRole("button", { name: "Upload dataset" }) as HTMLButtonElement;
  expect(upload.disabled).toBe(true);

  await userEvent.click(screen.getByRole("button", { name: "Back" }));
  await userEvent.click(screen.getByRole("button", { name: "Next" }));

  expect(
    (screen.getByRole("button", { name: "Upload dataset" }) as HTMLButtonElement).disabled,
  ).toBe(false);
});
