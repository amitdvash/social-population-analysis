import { ThemeProvider } from "@mui/material/styles";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { theme } from "../../../design-system/theme";
import { DateField, NOT_A_DAY, type DateFieldProps } from "./DateField";

function renderField(props: Partial<DateFieldProps> = {}) {
  const onChange = vi.fn();
  render(
    <ThemeProvider theme={theme}>
      <DateField
        label="From"
        value="2026-03-01"
        onChange={onChange}
        min="2026-02-10"
        max="2026-03-20"
        {...props}
      />
    </ThemeProvider>,
  );
  const field = screen.getByRole("group", { name: "From" });
  return { onChange, field, input: field.querySelector("input") as HTMLInputElement };
}

test("writes its day in English, e.g. 01 Mar 2026, and gives what is typed as YYYY-MM-DD", () => {
  const { onChange, input } = renderField();
  expect(input.value).toBe("01 Mar 2026");

  fireEvent.change(input, { target: { value: "10 Mar 2026" } });

  expect(onChange).toHaveBeenLastCalledWith("2026-03-10");
});

test("what isn't a day gives NOT_A_DAY, so the page can say so", () => {
  const { onChange, input } = renderField();

  fireEvent.change(input, { target: { value: "next week" } });

  expect(onChange).toHaveBeenLastCalledWith(NOT_A_DAY);
});

test("its calendar offers only the days from min to max", async () => {
  renderField();

  await userEvent.click(screen.getByRole("button", { name: /Choose From/ }));

  const day = (name: string) => screen.getByRole("gridcell", { name });
  expect(day("20").hasAttribute("disabled")).toBe(false);
  expect(day("21").hasAttribute("disabled")).toBe(true);
});

test("a field without days is empty", () => {
  const { input } = renderField({ value: "", min: undefined, max: undefined, disabled: true });

  expect(input.value).toBe("");
  expect(input.disabled).toBe(true);
});

test("an error turns the field red and says how to fix it", () => {
  const { field } = renderField({ error: "Choose a date on or after From." });

  expect(field.getAttribute("aria-invalid")).toBe("true");
  expect(field.getAttribute("aria-describedby")).toBe(
    screen.getByText("Choose a date on or after From.").id,
  );
});

test("a year typed digit by digit stays that year, not 1900-something", () => {
  const { input } = renderField({ value: "0002-12-09", min: undefined, max: undefined });

  expect(input.value).toBe("09 Dec 0002");
});
