import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import { pages } from "./src/app/pages";

const external: Record<string, string> = {
  "@hanafubuki/extension-sdk/frame": "../../__hanafubuki/frame.js",
  "@hanafubuki/extension-sdk/ui": "../../__hanafubuki/ui.js",
  vue: "../../__hanafubuki/vue.js",
};
export default defineConfig(({ mode }) => {
  const page = pages.find((entry) => entry === mode) ?? pages[0];
  return {
    base: "./",
    plugins: [
      vue(),
      {
        name: "frame-entry",
        transformIndexHtml: {
          order: "pre",
          handler(html) {
            return html.replace("%PAGE%", page);
          },
        },
      },
    ],
    build: {
      outDir: "../ui/" + page,
      emptyOutDir: true,
      modulePreload: false,
      assetsDir: "",
      rollupOptions: {
        external: Object.keys(external),
        output: {
          paths: external,
          entryFileNames: "[name].js",
          assetFileNames: "[name][extname]",
          inlineDynamicImports: true,
        },
      },
    },
  };
});
