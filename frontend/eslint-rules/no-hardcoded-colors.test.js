import { RuleTester } from "eslint";
import { test } from "vitest";

import { noHardcodedColors } from "./no-hardcoded-colors.js";

const ruleTester = new RuleTester({
  languageOptions: { ecmaVersion: 2022, sourceType: "module" },
});

test("no-hardcoded-colors flags hex literals and allows everything else", () => {
  ruleTester.run("no-hardcoded-colors", noHardcodedColors, {
    valid: ["const x = tokens.color.accent;", 'const label = "Upload data";'],
    invalid: [
      { code: 'const x = "#fff";', errors: [{ messageId: "hardcodedColor" }] },
      { code: 'const x = "#F7941E";', errors: [{ messageId: "hardcodedColor" }] },
      { code: 'const x = "#f7941eaa";', errors: [{ messageId: "hardcodedColor" }] },
    ],
  });
});
