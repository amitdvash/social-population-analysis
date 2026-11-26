const HEX_COLOR = /^#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})$/i;

/** @type {import("eslint").Rule.RuleModule} */
export const noHardcodedColors = {
  meta: {
    type: "problem",
    docs: {
      description: "Disallow hex colour literals outside design-system/theme.ts",
    },
    schema: [],
    messages: {
      hardcodedColor:
        "'{{value}}' is a hardcoded colour. Add it to design-system/theme.ts and use the theme instead.",
    },
  },
  create(context) {
    return {
      Literal(node) {
        if (typeof node.value === "string" && HEX_COLOR.test(node.value)) {
          context.report({ node, messageId: "hardcodedColor", data: { value: node.value } });
        }
      },
    };
  },
};
