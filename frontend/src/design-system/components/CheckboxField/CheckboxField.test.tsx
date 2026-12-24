import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { theme } from "../../theme";
import { CheckboxField } from "./CheckboxField";

function renderCheckbox(checked: boolean, disabled = false) {
  const onChange = vi.fn();
  render(
    <ThemeProvider theme={theme}>
      <CheckboxField label="mbti" checked={checked} onChange={onChange} disabled={disabled} />
    </ThemeProvider>,
  );
  return { onChange, checkbox: screen.getByRole<HTMLInputElement>("checkbox", { name: "mbti" }) };
}

test("shows whether it is ticked", () => {
  expect(renderCheckbox(true).checkbox.checked).toBe(true);
});

test("clicking the label ticks an unticked box", async () => {
  const { onChange } = renderCheckbox(false);

  await userEvent.click(screen.getByText("mbti"));

  expect(onChange).toHaveBeenCalledWith(true);
});

test("clicking a ticked box unticks it", async () => {
  const { onChange, checkbox } = renderCheckbox(true);

  await userEvent.click(checkbox);

  expect(onChange).toHaveBeenCalledWith(false);
});

test("a disabled box can't be unticked", () => {
  expect(renderCheckbox(true, true).checkbox.disabled).toBe(true);
});
