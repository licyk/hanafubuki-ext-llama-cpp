<script setup lang="ts">
import { onScopeDispose } from "vue";
import * as frame from "@hanafubuki/extension-sdk/frame";
import { AsyncRegion, InfoBar } from "@hanafubuki/extension-sdk/ui";
import { currentPage } from "./pages";
import { manager } from "../shared/manager";
import Releases from "../features/releases/Releases.vue";
import Models from "../features/models/Models.vue";
import Builds from "../features/builds/Builds.vue";

const page = manager(currentPage(), frame);
page.locale = frame.locale() || "en";
let ready = false;
let connected = true;
const reload = (force = false) => {
  if (ready && connected) void page.refresh(force);
};
const off = [
  frame.onHeaderAction((action) => {
    if (action === "refresh") reload(true);
  }),
  frame.onLocale((locale) => {
    if (page.locale !== locale) {
      page.locale = locale;
      reload();
    }
  }),
  frame.onBackend((state) => {
    const wasConnected = connected;
    connected = state.state === "active";
    if (!connected) page.disconnect(state.reason);
    else if (!wasConnected) reload();
  }),
  frame.onSettings(() => reload()),
  frame.onLayout(
    (box) => (page.compact = box.density === "compact" || box.width < 460),
  ),
  frame.onLayoutReady(() => {
    ready = true;
    reload();
  }),
];
onScopeDispose(() => {
  off.forEach((fn) => fn());
  page.disconnect();
});
frame.ready();
</script>
<template>
  <main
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
        <Builds :page="page" :status="page.status" />
      </div>
    </AsyncRegion>
  </main>
</template>
