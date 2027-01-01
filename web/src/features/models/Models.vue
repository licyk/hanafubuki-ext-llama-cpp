<script setup lang="ts">
import { computed, ref } from "vue";
import {
  BaseInput,
  ConfirmDialog,
  InfoBar,
  RefreshButton,
  SectionShell,
  SettingsGroup,
  SettingsRow,
  useDeferredPresence,
} from "../../shared/nativeUi";
import type { Page } from "../../shared/manager";

const props = defineProps<{ page: Page }>();
const inventory = computed(() => props.page.models);
const repo = ref("");
const file = ref("");
const pending = ref("");
const dialog = useDeferredPresence(
  () => !!pending.value,
  () => (pending.value = ""),
);
const locked = computed(() => {
  const page = props.page;
  return (
    !inventory.value ||
    inventory.value.running ||
    page.loading ||
    page.busy ||
    page.submitted ||
    !!page.error
  );
});
const warning = computed(
  () =>
    props.page.t("deleteWarning", inventory.value?.path + "/" + pending.value) +
    (inventory.value?.selected === pending.value
      ? " " + props.page.t("changeModel")
      : ""),
);
function details(size: number, modified: number) {
  const unit = Math.min(
    4,
    Math.floor(Math.log(Math.max(1, size)) / Math.log(1024)),
  );
  const value = (size / 1024 ** unit).toLocaleString(props.page.locale, {
    maximumFractionDigits: 2,
  });
  return (
    value +
    " " +
    ["B", "KiB", "MiB", "GiB", "TiB"][unit] +
    " · " +
    new Date(modified * 1000).toLocaleString(props.page.locale)
  );
}
async function remove() {
  await props.page.manageModel({ path: pending.value });
  pending.value = "";
}
</script>
<template>
  <SectionShell
    :title="page.t('modelsTitle')"
    :help="inventory?.path"
    :loading="page.loading"
    :error="page.error"
    :has-content="!!inventory"
    @retry="page.refresh(true)"
  >
    <template #actions>
      <RefreshButton
        :busy="page.loading"
        :disabled="page.busy"
        :label="page.t('refresh')"
        @click="page.refresh(true)"
      />
    </template>
    <InfoBar
      v-if="inventory?.running"
      severity="info"
      :message="page.t('stopModels')"
    />
    <InfoBar
      v-if="page.actionError"
      severity="error"
      :message="page.actionError"
      @dismiss="page.actionError = ''"
    />
    <InfoBar
      v-if="page.submitted"
      severity="info"
      :message="page.t('modelSubmitted')"
    >
      <template #action>
        <button type="button" class="btn" :disabled="page.busy || !page.downloadTaskId" @click="page.cancelModelDownload()">
          {{ page.t('cancelModelDownload') }}
        </button>
      </template>
    </InfoBar>
    <InfoBar v-if="page.modelDeleted" severity="success" :message="page.t('modelDeleted')" @dismiss="page.modelDeleted = false" />
    <InfoBar
      v-if="page.modelWarning"
      severity="warning"
      :message="page.t('changeModel')"
    />
    <form
      class="stack"
      @submit.prevent="
        page.manageModel({ hfRepo: repo.trim(), hfFile: file.trim() })
      "
    >
      <SettingsGroup>
        <SettingsRow
          :title="page.t('repoLabel')"
          control-id="repo"
          :stacked="page.compact"
        >
          <BaseInput
            id="repo"
            v-model="repo"
            placeholder="owner/repo"
            :disabled="locked"
            required
          />
        </SettingsRow>
        <SettingsRow
          :title="page.t('fileLabel')"
          control-id="file"
          :stacked="page.compact"
        >
          <BaseInput
            id="file"
            v-model="file"
            placeholder="Q4/model.gguf"
            :disabled="locked"
            required
          />
        </SettingsRow>
      </SettingsGroup>
      <div class="actions">
        <button
          class="btn btn-primary"
          type="submit"
          :disabled="locked || !repo.trim() || !file.trim()"
        >
          {{ page.t("downloadModel") }}
        </button>
        <span class="caption">{{ page.t("routerHelp") }}</span>
      </div>
    </form>
    <SettingsGroup
      v-if="inventory?.rows.length"
      :title="'GGUF · ' + inventory.rows.length"
    >
      <SettingsRow
        v-for="row in inventory.rows"
        :key="row.name"
        :title="row.name"
        :description="details(row.size, row.modified)"
        :stacked="page.compact"
      >
        <div class="actions">
          <span v-if="row.name === inventory.selected" class="caption">{{
            page.t("startupModel")
          }}</span>
          <button
            type="button"
            class="btn"
            :disabled="locked"
            @click="pending = row.name"
          >
            {{ page.t("deleteModel") }}
          </button>
        </div>
      </SettingsRow>
    </SettingsGroup>
    <p v-else-if="inventory" class="caption">{{ page.t("emptyModels") }}</p>
    <ConfirmDialog
      v-if="dialog.present"
      :open="dialog.open"
      :title="page.t('deleteTitle')"
      :message="warning"
      :confirm-label="page.t('deleteModel')"
      :confirm-disabled="locked"
      :busy="page.busy"
      @confirm="remove"
      @close="dialog.closed"
    />
  </SectionShell>
</template>
