// A hex colour as one whole word. The trailing \b keeps #fffff (5 digits, not a colour)
// from matching as #ffff.
const HEX_COLOR = /^#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})\b$/i;
const FUNCTIONAL_COLOR = /\b(rgba?|hsla?)\(/i;

// A string is only a colour when it reads like a CSS value: nothing but colours, lengths
// and CSS words, e.g. "#fff", "1px solid #ccc", "border: 1px solid #ccc;" or
// "0 4px 16px #2b2b2e29". Ordinary text such as "Run #123" or "Section #add" is not a
// colour, even though "#123" and "#add" are valid hex by accident.
const CSS_LENGTH = /^-?(\d+\.?\d*|\.\d+)(px|rem|em|%|vh|vw|pt|s|ms|deg)?$/i;
const CSS_PROPERTY = /^[a-z-]+:$/i;
const CSS_WORDS = new Set([
  "solid",
  "dashed",
  "dotted",
  "double",
  "inset",
  "outset",
  "none",
  "transparent",
  "currentcolor",
  "inherit",
  "initial",
  "unset",
  "!important",
  "linear-gradient",
  "radial-gradient",
  "conic-gradient",
  "calc",
  "var",
  "color-mix",
]);

function isColorValue(value) {
  if (FUNCTIONAL_COLOR.test(value)) {
    return true;
  }
  const words = value
    .replace(/[(),;]/g, " ")
    .split(/\s+/)
    .filter(Boolean);
  const isCssWord = (word) =>
    HEX_COLOR.test(word) ||
    CSS_LENGTH.test(word) ||
    CSS_PROPERTY.test(word) ||
    CSS_WORDS.has(word.toLowerCase());
  return words.some((word) => HEX_COLOR.test(word)) && words.every(isCssWord);
}

// A fragment link like href="#add" is a valid hex string by accident, never a colour.
const LINK_ATTRIBUTES = new Set(["href", "to", "xlinkHref"]);

/** @type {import("eslint").Rule.RuleModule} */
export const noHardcodedColors = {
  meta: {
    type: "problem",
    docs: {
      description: "Disallow colour literals outside design-system/theme.ts",
    },
    schema: [],
    messages: {
      hardcodedColor:
        "'{{value}}' is a hardcoded colour. Add it to design-system/theme.ts and use the theme instead.",
    },
  },
  create(context) {
    function isLinkAttributeValue(node) {
      const parent = node.parent;
      return (
        parent?.type === "JSXAttribute" &&
        parent.name?.type === "JSXIdentifier" &&
        LINK_ATTRIBUTES.has(parent.name.name)
      );
    }

    function check(node, value) {
      if (!isColorValue(value)) {
        return;
      }
      context.report({ node, messageId: "hardcodedColor", data: { value } });
    }

    return {
      Literal(node) {
        if (typeof node.value === "string" && !isLinkAttributeValue(node)) {
          check(node, node.value);
        }
      },
      TemplateElement(node) {
        check(node, node.value.raw);
      },
    };
  },
};
