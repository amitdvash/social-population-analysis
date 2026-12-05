import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { ChartLegend } from "./ChartLegend";

test("lists each series by name", () => {
  render(
    <ChartLegend
      series={[
        { label: "Doctors", color: "orange" },
        { label: "Nurses", color: "grey" },
      ]}
    />,
  );

  expect(screen.getAllByRole("listitem").map((item) => item.textContent)).toEqual([
    "Doctors",
    "Nurses",
  ]);
});
