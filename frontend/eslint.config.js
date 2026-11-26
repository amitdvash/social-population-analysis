import js from "@eslint/js";
import prettier from "eslint-config-prettier";
import { defineConfig, globalIgnores } from "eslint/config";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import globals from "globals";
import tseslint from "typescript-eslint";

import { noHardcodedColors } from "./eslint-rules/no-hardcoded-colors.js";

export default defineConfig([
  globalIgnores(["dist"]),
  {
    files: ["**/*.{ts,tsx}"],
    plugins: { local: { rules: { "no-hardcoded-colors": noHardcodedColors } } },
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      globals: globals.browser,
    },
    rules: {
      "local/no-hardcoded-colors": "error",
    },
  },
  // The config and the local rules are plain JS, and the pre-commit eslint hook matches
  // .js too, so they get linted and the colour rule applies there as well.
  {
    files: ["**/*.js"],
    plugins: { local: { rules: { "no-hardcoded-colors": noHardcodedColors } } },
    extends: [js.configs.recommended],
    languageOptions: {
      globals: globals.node,
    },
    rules: {
      "local/no-hardcoded-colors": "error",
    },
  },
  // Only theme.ts may hold the real colour values; every other file takes them from it.
  {
    files: ["src/design-system/theme.ts"],
    rules: {
      "local/no-hardcoded-colors": "off",
    },
  },
  // The rule's own tests contain colour literals as test input.
  {
    files: ["eslint-rules/*.test.js"],
    rules: {
      "local/no-hardcoded-colors": "off",
    },
  },
  // Last, so formatting rules that would fight Prettier are switched off.
  prettier,
]);
