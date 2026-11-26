import { RuleTester } from "eslint";
import { test } from "vitest";

import { noHardcodedColors } from "./no-hardcoded-colors.js";

const ruleTester = new RuleTester({
  languageOptions: {
    ecmaVersion: 2022,
    sourceType: "module",
    parserOptions: { ecmaFeatures: { jsx: true } },
  },
});

test("no-hardcoded-colors flags colour literals and allows everything else", () => {
  ruleTester.run("no-hardcoded-colors", noHardcodedColors, {
    valid: [
      "const x = tokens.color.accent;",
      'const label = "Upload data";',
      // A fragment link is a hex string by accident, not a colour.
      'const link = <a href="#add">Add</a>;',
      'const link = <Link to="#faded">Jump</Link>;',
      // Five hex digits is not a colour.
      'const x = "#fffff";',
    ],
    invalid: [
      { code: 'const x = "#fff";', errors: [{ messageId: "hardcodedColor" }] },
      { code: 'const x = "#F7941E";', errors: [{ messageId: "hardcodedColor" }] },
      { code: 'const x = "#f7941eaa";', errors: [{ messageId: "hardcodedColor" }] },
      // Embedded in a larger value.
      { code: 'const x = "1px solid #ccc";', errors: [{ messageId: "hardcodedColor" }] },
      // Template literal.
      { code: "const x = `#fff`;", errors: [{ messageId: "hardcodedColor" }] },
      // Functional notation.
      { code: 'const x = "rgb(0, 0, 0)";', errors: [{ messageId: "hardcodedColor" }] },
      { code: 'const x = "rgba(0, 0, 0, 0.5)";', errors: [{ messageId: "hardcodedColor" }] },
    ],
  });
});
