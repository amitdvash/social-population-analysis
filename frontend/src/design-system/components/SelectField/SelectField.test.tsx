import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { theme } from "../../theme";
import { SelectField, type SelectFieldProps } from "./SelectField";

const OPTIONS = [
  { value: "author_id", label: "author_id" },
  { value: "username", label: "username" },
];

function renderField(props: Partial<SelectFieldProps> = {}) {
  const onChange = vi.fn();
  render(
    <ThemeProvider theme={theme}>
      <SelectField
        label="Author id"
        value=""
        options={OPTIONS}
        onChange={onChange}
        placeholder="Choose a column"
        {...props}
      />
    </ThemeProvider>,
  );
  return { onChange };
}

test("shows the label, the placeholder and the helper text", () => {
  renderField({ helperText: "The column that identifies each author." });

  expect(screen.getByRole("combobox", { name: "Author id" })).toBeTruthy();
  expect(screen.getByText("Choose a column")).toBeTruthy();
  expect(screen.getByText("The column that identifies each author.")).toBeTruthy();
});

test("choosing an option passes its value to onChange", async () => {
  const { onChange } = renderField();

  await userEvent.click(screen.getByRole("combobox", { name: "Author id" }));
  await userEvent.click(screen.getByRole("option", { name: "username" }));

  expect(onChange).toHaveBeenCalledWith("username");
});

test("shows the chosen option's label instead of the placeholder", () => {
  renderField({ value: "author_id" });

  expect(screen.getByRole("combobox").textContent).toBe("author_id");
  expect(screen.queryByText("Choose a column")).toBeNull();
});

test("an error replaces the helper text and marks the field invalid", () => {
  renderField({
    helperText: "The column that identifies each author.",
    error: "Choose the column that holds the author id.",
  });

  expect(screen.getByText("Choose the column that holds the author id.")).toBeTruthy();
  expect(screen.queryByText("The column that identifies each author.")).toBeNull();
  expect(screen.getByRole("combobox").getAttribute("aria-invalid")).toBe("true");
});

test("a disabled field can't be opened", async () => {
  renderField({ disabled: true });

  const field = screen.getByRole("combobox");
  await userEvent.click(field);

  expect(field.getAttribute("aria-disabled")).toBe("true");
  expect(screen.queryByRole("option")).toBeNull();
});

test("an empty error string is no error: the helper text stays and the field is valid", () => {
  renderField({ helperText: "The column that identifies each author.", error: "" });

  expect(screen.getByText("The column that identifies each author.")).toBeTruthy();
  expect(screen.getByRole("combobox").getAttribute("aria-invalid")).not.toBe("true");
});

test("a disabled option is listed but can't be chosen", async () => {
  renderField({ options: [{ value: "username", label: "username", disabled: true }] });

  await userEvent.click(screen.getByRole("combobox", { name: "Author id" }));

  expect(screen.getByRole("option", { name: "username" }).getAttribute("aria-disabled")).toBe(
    "true",
  );
});
