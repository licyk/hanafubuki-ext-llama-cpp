<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from "vue";
import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import { nativeRpc } from "../shared/client";
import { SettingsGroup, SettingsRow, InfoBar } from "../shared/nativeUi";
const props=defineProps<{api:ExtensionApi;instanceId:string}>();
const rows=ref<{label:string;value:string}[]>([]), error=ref("");let disposed=false;
onMounted(async()=>{try{const result=await nativeRpc<{rows:{label:string;value:string}[]}>(props.api,"overview",{instanceId:props.instanceId});if(!disposed)rows.value=result.rows;}catch(e){if(!disposed)error.value=String(e);}});
onBeforeUnmount(()=>disposed=true);
</script>
<template><div class="hf-llama"><InfoBar v-if="error" severity="error" :message="error"/><SettingsGroup v-if="rows.length" title="llama.cpp"><SettingsRow v-for="row in rows" :key="row.label" :title="row.label"><span>{{row.value}}</span></SettingsRow></SettingsGroup></div></template>
