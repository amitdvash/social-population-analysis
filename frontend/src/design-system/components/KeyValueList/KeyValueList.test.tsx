import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { KeyValueList } from "./KeyValueList";

test("pairs each label with its value", () => {
  render(<KeyValueList items={[{ label: "Authors", value: "4,120" }]} />);

  expect(screen.getByRole("term").textContent).toBe("Authors");
  expect(screen.getByRole("definition").textContent).toBe("4,120");
});

test("shows every item when labels repeat", () => {
  const consoleError = vi.spyOn(console, "error");
  render(
    <KeyValueList
      items={[
        { label: "5 Dec 2026, 09:12", value: "Stopped" },
        { label: "5 Dec 2026, 09:12", value: "Resumed" },
      ]}
    />,
  );

  expect(screen.getAllByRole("definition").map((value) => value.textContent)).toEqual([
    "Stopped",
    "Resumed",
  ]);
  expect(consoleError).not.toHaveBeenCalled();
});
