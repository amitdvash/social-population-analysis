import { render } from "@testing-library/react";
import { expect, test } from "vitest";

import favicon from "../../../../public/favicon.svg?raw";
import { tokens } from "../../theme";
import { PopulationsMark } from "./PopulationsMark";

function circles(root: ParentNode) {
  return Array.from(root.querySelectorAll("circle"), (circle) =>
    ["cx", "cy", "r"].map((name) => circle.getAttribute(name)),
  );
}

test("the favicon is the logo mark on the accent colour", () => {
  // The favicon is a static file, so only this test keeps its copy in step.
  const svg = new DOMParser().parseFromString(favicon, "image/svg+xml");
  const mark = render(<PopulationsMark />).container;

  expect(circles(mark)).toHaveLength(3);
  expect(circles(svg)).toEqual(circles(mark));
  expect(svg.querySelector("rect")?.getAttribute("fill")).toBe(tokens.color.accent);
});
