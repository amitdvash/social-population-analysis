import TextField from "@mui/material/TextField";
import { ThemeProvider } from "@mui/material/styles";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, test, vi } from "vitest";

import { theme } from "../../theme";
import { FormWizard } from "./FormWizard";

type HarnessProps = { onFinish?: () => void | Promise<void>; onCancel?: () => void };

// Like a real page: it owns the form values, the wizard only owns the current step.
function Harness({ onFinish = vi.fn(), onCancel = vi.fn() }: HarnessProps) {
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
