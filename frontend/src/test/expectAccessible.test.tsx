import { render } from "@testing-library/react";
import { expect, test } from "vitest";

import { expectAccessible } from "./expectAccessible";

test("fails on a button with no name, which a screen reader can't announce", async () => {
  const { container } = render(<button />);

  await expect(expectAccessible(container)).rejects.toThrow();
});
