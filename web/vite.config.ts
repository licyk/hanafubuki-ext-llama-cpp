import { defineConfig, type Plugin } from "vite";
import vue from "@vitejs/plugin-vue";
import * as hostVue from "vue";
import { hanafubukiExtension } from "@hanafubuki/extension-sdk/vite";
function bridge():Plugin { return {name:"llama-shared-runtime",enforce:"pre",configResolved(config){config.build.rollupOptions.external=()=>false;},resolveId(id){if(id==="vue")return "\0llama-host-vue";},load(id){if(id!=="\0llama-host-vue")return;const names=Object.keys(hostVue).filter(k=>/^[A-Za-z_$][\w$]*$/.test(k)&&k!=="default");return `const mod=globalThis.__hanafubukiRuntime?.vue;if(!mod)throw Error("Host Vue unavailable");export const {${names.join(",")}}=mod;export default mod;`;}};}
export default defineConfig({plugins:[bridge(),vue(),hanafubukiExtension({manifest:"../extension.json"})as unknown as Plugin],build:{outDir:"../dist",emptyOutDir:false}});
