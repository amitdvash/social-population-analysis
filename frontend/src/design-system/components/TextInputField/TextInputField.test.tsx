import { ThemeProvider } from "@mui/material/styles";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { theme } from "../../theme";
import { TextInputField } from "./TextInputField";

test("is labelled, describes itself with the helper text and reports typing", async () => {
  const onChange = vi.fn();
  render(
    <ThemeProvider theme={theme}>
      <TextInputField
        label="Project name"
        helperText="Must be unique."
        value=""
        onChange={onChange}
      />
    </ThemeProvider>,
  );

  const input = screen.getByLabelText("Project name");
  expect(input.getAttribute("aria-describedby")).toBe(screen.getByText("Must be unique.").id);
  await userEvent.type(input, "a");
  expect(onChange).toHaveBeenCalledWith("a");
});

test("an error replaces the helper text and marks the field invalid", () => {
  render(
    <ThemeProvider theme={theme}>
      <TextInputField
        label="Email"
        helperText="The user logs in with this email."
        error="Enter an email address."
        value="x"
        onChange={vi.fn()}
      />
    </ThemeProvider>,
  );

  expect(screen.getByText("Enter an email address.")).toBeTruthy();
  expect(screen.queryByText("The user logs in with this email.")).toBeNull();
  expect(screen.getByLabelText("Email").getAttribute("aria-invalid")).toBe("true");
});

test("a date field reports the chosen day as YYYY-MM-DD", () => {
  const onChange = vi.fn();
  render(
    <ThemeProvider theme={theme}>
      <TextInputField label="From" type="date" value="" onChange={onChange} />
    </ThemeProvider>,
  );

  const input = screen.getByLabelText("From") as HTMLInputElement;
  expect(input.type).toBe("date");
  fireEvent.change(input, { target: { value: "2026-12-09" } });
  expect(onChange).toHaveBeenCalledWith("2026-12-09");
});
