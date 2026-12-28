<script setup lang="ts">
import { defineComponent, h } from "vue";
import { ExtensionIcon } from "@hanafubuki/extension-sdk/ui";

const props = defineProps<{ name: string; size?: 12 | 16 | 20 | 24 }>();

/**
 * The host resolves `name` from its Lucide catalogue asynchronously; until it
 * does (or when a name is missing) draw the same glyph, so the button never
 * loses its icon.
 */
const fallback = defineComponent({
  props: { size: { type: Number, default: 16 } },
  setup(size) {
    return () => {
      const common = {
        width: size.size,
        height: size.size,
        viewBox: "0 0 24 24",
        fill: "none",
        stroke: "currentColor",
        "stroke-width": 2,
        "stroke-linecap": "round" as const,
        "stroke-linejoin": "round" as const,
        "aria-hidden": "true" as const,
      };
      if (props.name === "cpu") {
        return h("svg", common, [
          h("rect", { width: 16, height: 16, x: 4, y: 4, rx: 2 }),
          h("rect", { width: 6, height: 6, x: 9, y: 9, rx: 1 }),
          h("path", { d: "M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2" }),
        ]);
      }
      return h("svg", common, [
        h("circle", { cx: 12, cy: 12, r: 10 }),
        h("path", { d: "m16 12-4-4-4 4" }),
        h("path", { d: "M12 16V8" }),
      ]);
    };
  },
});
</script>
<template>
  <ExtensionIcon
    :size="size ?? 16"
    :icon="{ lucide: name }"
    :fallback="fallback"
  />
</template>
