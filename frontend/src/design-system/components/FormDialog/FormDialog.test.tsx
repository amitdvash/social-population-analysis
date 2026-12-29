import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { mockScreenWidth } from "../../../shared/mockScreenWidth";
import { theme } from "../../theme";
import { FormDialog } from "./FormDialog";

function renderDialog(onConfirm: () => void | Promise<void>, onCancel = vi.fn()) {
  render(
    <ThemeProvider theme={theme}>
      <FormDialog
        open
        title="New project"
        description="You become the owner."
        confirmLabel="Create project"
        onConfirm={onConfirm}
        onCancel={onCancel}
      >
        <p>Fields</p>
      </FormDialog>
    </ThemeProvider>,
  );
}

test("is named by its title and shows its description and fields", () => {
  renderDialog(vi.fn());

  expect(screen.getByRole("dialog", { name: "New project" })).toBeTruthy();
  expect(screen.getByText("You become the owner.")).toBeTruthy();
  expect(screen.getByText("Fields")).toBeTruthy();
});

test("the buttons are disabled while the action runs", async () => {
  let finish: () => void = () => undefined;
  renderDialog(() => new Promise<void>((resolve) => (finish = resolve)));

  await userEvent.click(screen.getByRole("button", { name: "Create project" }));

  expect((screen.getByRole("button", { name: "Cancel" }) as HTMLButtonElement).disabled).toBe(true);
  finish();
});

test("Cancel calls onCancel", async () => {
  const onCancel = vi.fn();
  renderDialog(vi.fn(), onCancel);

  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));

  expect(onCancel).toHaveBeenCalledTimes(1);
});

test("on a phone it fills the screen, with its buttons still there", () => {
  mockScreenWidth(390);
  renderDialog(vi.fn());

  const dialog = screen.getByRole("dialog", { name: "New project" });
  expect(dialog.className).toContain("MuiDialog-paperFullScreen");
  expect(screen.getByRole("button", { name: "Create project" })).toBeTruthy();
});

test("on a desktop it is a centred box, not full screen", () => {
  renderDialog(vi.fn());

  expect(screen.getByRole("dialog", { name: "New project" }).className).not.toContain(
    "MuiDialog-paperFullScreen",
  );
});

test("without a confirm label it has only its cancel button", () => {
  render(
    <ThemeProvider theme={theme}>
      <FormDialog
        open
        title="Models"
        description="Your list."
        cancelLabel="Close"
        onCancel={vi.fn()}
      />
    </ThemeProvider>,
  );

  expect(screen.getAllByRole("button").map((button) => button.textContent)).toEqual(["Close"]);
});
