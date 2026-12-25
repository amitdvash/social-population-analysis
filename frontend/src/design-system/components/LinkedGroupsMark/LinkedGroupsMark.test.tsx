import { render } from "@testing-library/react";
import { expect, test } from "vitest";

import favicon from "../../../../public/favicon.svg?raw";
import { tokens } from "../../theme";
import { LinkedGroupsMark } from "./LinkedGroupsMark";

function shapes(root: ParentNode) {
  return Array.from(root.querySelectorAll("path, circle"), (shape) =>
    ["d", "cx", "cy", "r"].map((name) => shape.getAttribute(name)),
  );
}

test("the favicon is the logo mark on the accent colour", () => {
  // The favicon is a static file, so only this test keeps its copy in step.
  const svg = new DOMParser().parseFromString(favicon, "image/svg+xml");
  const mark = render(<LinkedGroupsMark />).container;

  expect(shapes(mark)).toHaveLength(7);
  expect(shapes(svg)).toEqual(shapes(mark));
  expect(svg.querySelector("rect")?.getAttribute("fill")?.toLowerCase()).toBe(tokens.color.accent);
});
