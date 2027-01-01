import { defineConfig, type Plugin } from "vite";
import vue from "@vitejs/plugin-vue";
import { hanafubukiExtension } from "@hanafubuki/extension-sdk/vite";
export default defineConfig({plugins:[vue(),hanafubukiExtension({manifest:"../extension.json"})as unknown as Plugin],build:{outDir:"../dist",emptyOutDir:false}});
