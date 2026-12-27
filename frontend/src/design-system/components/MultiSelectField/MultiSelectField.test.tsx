import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { theme } from "../../theme";
import { MultiSelectField, type MultiSelectFieldProps } from "./MultiSelectField";

const OPTIONS = [
  { value: "en", label: "en · 4,210 posts" },
  { value: "he", label: "he · 1,200 posts" },
  { value: "ar", label: "ar · 90 posts" },
];

function renderField(props: Partial<MultiSelectFieldProps> = {}) {
  const onChange = vi.fn();
  render(
    <ThemeProvider theme={theme}>
      <MultiSelectField
        label="Languages"
        value={[]}
        options={OPTIONS}
        onChange={onChange}
        placeholder="All languages"
        {...props}
      />
    </ThemeProvider>,
  );
  return { onChange };
}

test("shows the label, the placeholder and the helper text", () => {
  renderField({ helperText: "Only posts in these languages." });

  expect(screen.getByRole("combobox", { name: "Languages" }).textContent).toBe("All languages");
  expect(screen.getByText("Only posts in these languages.")).toBeTruthy();
});

test("ticking an option adds it to the chosen ones, in the options' order", async () => {
  const { onChange } = renderField({ value: ["he"] });

  await userEvent.click(screen.getByRole("combobox", { name: "Languages" }));
  await userEvent.click(screen.getByRole("option", { name: "en · 4,210 posts" }));

  expect(onChange).toHaveBeenCalledWith(["en", "he"]);
  // The menu stays open, to tick another.
  expect(screen.getByRole("listbox")).toBeTruthy();
});

test("unticking a chosen option removes it", async () => {
  const { onChange } = renderField({ value: ["en", "he"] });

  await userEvent.click(screen.getByRole("combobox", { name: "Languages" }));
  const english = screen.getByRole("option", { name: "en · 4,210 posts" });
  expect(english.getAttribute("aria-selected")).toBe("true");
  await userEvent.click(english);

  expect(onChange).toHaveBeenCalledWith(["he"]);
});

test("the field lists the chosen options", () => {
  renderField({ value: ["en", "ar"] });

  expect(screen.getByRole("combobox").textContent).toBe("en · 4,210 posts, ar · 90 posts");
});

test("an error replaces the helper text and marks the field invalid", () => {
  renderField({ helperText: "Only posts in these languages.", error: "Choose a language." });

  expect(screen.queryByText("Only posts in these languages.")).toBeNull();
  expect(screen.getByText("Choose a language.")).toBeTruthy();
  expect(screen.getByRole("combobox").getAttribute("aria-describedby")).toBeTruthy();
});
