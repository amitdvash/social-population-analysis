import { render } from "@testing-library/react";
import { expect, test } from "vitest";

import { App } from "./App";

test("App applies MUI's baseline styles to the page", () => {
  render(<App />);

  expect(getComputedStyle(document.body).backgroundColor).toBe("rgb(255, 255, 255)");
});
