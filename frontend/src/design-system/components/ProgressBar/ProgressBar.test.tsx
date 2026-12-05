import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { ProgressBar } from "./ProgressBar";

test("shows the caption and percent, and names the bar", () => {
  render(<ProgressBar value={30} label="Authors scored" caption="1,240 / 4,120 authors" />);

  const bar = screen.getByRole("progressbar", { name: "Authors scored" });
  expect(bar.getAttribute("aria-valuenow")).toBe("30");
  expect(screen.getByText("1,240 / 4,120 authors")).toBeTruthy();
  expect(screen.getByText("30%")).toBeTruthy();
});
