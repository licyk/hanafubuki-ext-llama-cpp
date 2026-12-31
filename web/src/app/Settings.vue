<script setup lang="ts">
import { onMounted, ref } from "vue";
import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import { BaseDropdown, InfoBar, PanelHeader, SettingsGroup, SettingsRow } from "../shared/nativeUi";
import en from "../../../locales/en.json";
import zh from "../../../locales/zh.json";
const props = defineProps<{api:ExtensionApi}>();
const t = (document.documentElement.lang||navigator.language).startsWith("zh")?zh:en;
const values = ref<Record<string,unknown>>({});
const error = ref("");
const busy = ref(false);
const choices = ["auto","always","off"].map(value=>({value,label:t.settings[value as "auto"|"always"|"off"]}));
const fields = ["githubMirror", "huggingfaceMirror"] as const;
onMounted(async()=>{try{values.value=await props.api.settings.get();}catch(e){error.value=String(e);}});
async function update(key:typeof fields[number], value:string){if(!choices.some(o=>o.value===value)||busy.value)return;busy.value=true;error.value="";try{values.value=await props.api.settings.patch({[key]:value});}catch(e){error.value=String(e);}finally{busy.value=false;}}
</script>
<template>
  <div class="hf-llama">
    <PanelHeader title="llama.cpp" :description="t.settings.githubMirrorHelp+' '+t.settings.huggingfaceMirrorHelp" description-as-help />
    <InfoBar v-if="error" severity="error" :message="error" />
    <SettingsGroup>
      <SettingsRow v-for="key in fields" :key="key" :title="t.settings[key]" :description="t.settings[key==='githubMirror'?'githubMirrorHelp':'huggingfaceMirrorHelp']">
        <BaseDropdown :label="t.settings[key]" :options="choices" :model-value="String(values[key]??'auto')" :disabled="busy" @update:model-value="(v:string)=>update(key,v)" />
      </SettingsRow>
    </SettingsGroup>
  </div>
</template>
