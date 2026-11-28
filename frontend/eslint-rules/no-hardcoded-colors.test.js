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
      // Ordinary text: "#123" and "#add" are valid hex by accident, not colours.
      'const x = "Run #123";',
      "const x = `batch #1024`;",
      'const x = "Section #add";',
      'const x = "Job #1 finished, see #abc";',
      "const x = `Run #${id}`;",
    ],
    invalid: [
      { code: 'const x = "#fff";', errors: [{ messageId: "hardcodedColor" }] },
      { code: 'const x = "#F7941E";', errors: [{ messageId: "hardcodedColor" }] },
      { code: 'const x = "#f7941eaa";', errors: [{ messageId: "hardcodedColor" }] },
      // Embedded in a larger value.
      { code: 'const x = "1px solid #ccc";', errors: [{ messageId: "hardcodedColor" }] },
      // A whole CSS declaration, and a shadow.
      { code: 'const x = "border: 1px solid #ccc;";', errors: [{ messageId: "hardcodedColor" }] },
      { code: 'const x = "0 4px 16px #2b2b2e29";', errors: [{ messageId: "hardcodedColor" }] },
      {
        code: 'const x = "linear-gradient(#fff, #000)";',
        errors: [{ messageId: "hardcodedColor" }],
      },
      // A colour by itself, even one that looks like a number.
      { code: 'const x = "#123";', errors: [{ messageId: "hardcodedColor" }] },
      // Template literal.
      { code: "const x = `#fff`;", errors: [{ messageId: "hardcodedColor" }] },
      { code: "const x = `1px solid #fff`;", errors: [{ messageId: "hardcodedColor" }] },
      // Functional notation.
      { code: 'const x = "rgb(0, 0, 0)";', errors: [{ messageId: "hardcodedColor" }] },
      { code: 'const x = "rgba(0, 0, 0, 0.5)";', errors: [{ messageId: "hardcodedColor" }] },
    ],
  });
});
