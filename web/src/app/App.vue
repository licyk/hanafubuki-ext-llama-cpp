<script setup lang="ts">
import { onMounted, onScopeDispose, ref } from "vue";
import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import { AsyncRegion, InfoBar, RefreshButton } from "../shared/nativeUi";
import type { PageId } from "./pages";
import { nativeClient } from "../shared/client";
import { manager } from "../shared/manager";
import Releases from "../features/releases/Releases.vue";
import Models from "../features/models/Models.vue";
import Builds from "../features/builds/Builds.vue";
const props = defineProps<{api:ExtensionApi; instanceId:string; id:PageId}>();
const emit = defineEmits<{(e:"change", id:PageId):void}>();
const page = manager(props.id, nativeClient(props.api, props.instanceId, id=>emit("change",id)));
page.locale = document.documentElement.lang || navigator.language || "en";
const el = ref<HTMLElement|null>(null);
let timer: ReturnType<typeof setInterval> | undefined;
let resize: ResizeObserver | undefined;
const reload = (force=false) => { if (!page.busy) void page.refresh(force); };
const lang = new MutationObserver(()=>{page.locale=document.documentElement.lang||navigator.language;reload();});
onMounted(()=>{reload();timer=setInterval(()=>{if(page.submitted&&!page.busy)reload();},2500);lang.observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});resize=new ResizeObserver(([entry])=>{if(entry)page.compact=entry.contentRect.width<460;});if(el.value)resize.observe(el.value);});
onScopeDispose(()=>{if(timer)clearInterval(timer);lang.disconnect();resize?.disconnect();page.disconnect();});
</script>
<template>
  <main ref="el" class="hf-llama"
    :class="{ compact: page.compact, fill: page.id !== 'builds' }"
    :aria-busy="page.loading"
  >
    <Releases v-if="page.id === 'releases'" :page="page" />
    <Models v-else-if="page.id === 'models'" :page="page" />
    <AsyncRegion
      v-else
      :state="page.status ? 'ready' : page.error ? 'error' : 'loading'"
      :loading-text="page.t('loading')"
    >
      <template #error
        ><InfoBar severity="error" :message="page.error"
          ><template #action
            ><button type="button" class="btn" @click="reload(true)">
              {{ page.t("retry") }}
            </button></template
          ></InfoBar
        ></template
      >
      <div v-if="page.status" class="stack">
        <InfoBar
          v-if="page.error"
          severity="error"
          :title="page.t('stale')"
          :message="page.error"
        >
          <template #action
            ><button type="button" class="btn" @click="reload(true)">
              {{ page.t("retry") }}
            </button></template
          >
        </InfoBar>
        <InfoBar
          v-if="page.actionError"
          severity="error"
          :message="page.actionError"
          @dismiss="page.actionError = ''"
        />
        <InfoBar
          v-if="page.submitted"
          severity="success"
          :message="page.t('started')"
        />
        <InfoBar
          v-if="!page.status.installed"
          :severity="page.status.serverPresent ? 'info' : 'warning'"
          :message="
            page.info(
              page.status.serverPresent ? 'untrackedHelp' : 'incomplete',
            )
          "
        />
        <InfoBar
          v-if="page.status.running"
          severity="info"
          :message="page.t('stop')"
        />
        <InfoBar
          v-if="page.releases?.stale || page.builds?.stale"
          severity="warning"
          :message="page.info('offline')"
        />
        <div class="actions"><RefreshButton :busy="page.loading" :disabled="page.busy" :label="page.t('refresh')" @click="reload(true)" /></div>
        <Builds :page="page" :status="page.status" />
      </div>
    </AsyncRegion>
  </main>
</template>
