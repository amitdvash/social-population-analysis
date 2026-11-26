// Matches a hex colour anywhere in a string, so "1px solid #ccc" is caught too. The
// trailing \b keeps #fffff (5 digits, not a colour) from matching as #ffff.
const HEX_COLOR = /#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})\b/i;
const FUNCTIONAL_COLOR = /\b(rgba?|hsla?)\(/i;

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
      if (!HEX_COLOR.test(value) && !FUNCTIONAL_COLOR.test(value)) {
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
