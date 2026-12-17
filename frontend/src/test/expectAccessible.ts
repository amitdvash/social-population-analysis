import axe from "axe-core";
import { expect } from "vitest";

/**
 * Fails with every accessibility problem axe finds in `container`: missing labels, wrong
 * roles, headings out of order and the like. jsdom draws nothing, so colour contrast is
 * left to the Figma kit, where the colours are chosen.
 */
export async function expectAccessible(container: Element) {
  const { violations } = await axe.run(container, {
    rules: { "color-contrast": { enabled: false } },
  });
  const found = violations.map(
    (violation) =>
      `${violation.id}: ${violation.help} (${violation.nodes.map((node) => node.target.join(" ")).join(", ")})`,
  );
  expect(found).toEqual([]);
}
