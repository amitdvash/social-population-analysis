import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { KeyValueList } from "./KeyValueList";

test("pairs each label with its value", () => {
  render(<KeyValueList items={[{ label: "Authors", value: "4,120" }]} />);

  expect(screen.getByRole("term").textContent).toBe("Authors");
  expect(screen.getByRole("definition").textContent).toBe("4,120");
});
