<script setup lang="ts">
import { computed, ref } from "vue";
import {
  DetailSummary,
  DescriptionList,
  StatusBadge,
  InfoBar,
  SectionShell,
  BaseInput,
  VersionEntryList,
} from "@hanafubuki/extension-sdk/ui";
import type { Page } from "../../shared/manager";
import type { Status } from "../../shared/contracts";
const props = defineProps<{ page: Page; status: Status }>();
const query = ref("");
const search = computed(() => query.value.trim().toLowerCase());
const entries = computed(() =>
  (props.page.releases?.rows ?? [])
    .filter((item) => item.tag.includes(search.value))
    .map((item) => ({
      id: item.tag,
      isCurrent: item.tag === props.status.installed?.tag,
      badges: [
        ...(item.tag === props.status.installed?.tag &&
        props.status.installed.variant
          ? [props.page.title(props.status.installed.variant)]
          : item.build
            ? [props.page.title(item.build.variant)]
            : []),
        ...(item.tag === props.status.version ? [props.page.t("pin")] : []),
        ...(item.date ? [item.date.slice(0, 10)] : []),
      ],
      switchTitle: props.page.t("switchTo", item.tag),
      disabledReason: item.build ? undefined : props.page.t("missing"),
    })),
);
const lookup = computed(
  () =>
    /^b[0-9]+$/.test(search.value) &&
    !entries.value.some((item) => item.id === search.value),
);
const latest = computed(() => props.page.releases?.latest);
</script>
<template>
  <DetailSummary title="llama.cpp" description="ggml-org/llama.cpp">
    <template #badges>
      <StatusBadge v-if="status.installed" tone="accent">{{
        status.installed.tag
      }}</StatusBadge>
      <StatusBadge v-if="status.installed?.variant" tone="neutral">{{
        page.title(status.installed.variant)
      }}</StatusBadge>
      <StatusBadge :dot="true" :tone="status.running ? 'success' : 'neutral'">{{
        page.info(status.running ? "running" : "stopped")
      }}</StatusBadge>
    </template>
  </DetailSummary>
  <DescriptionList
    class="fact"
    :rows="[
      {
        label: page.t('latest'),
        value: latest
          ? latest.tag + ' · ' + page.title(latest.variant)
          : page.loading
            ? '…'
            : '—',
      },
      {
        label: page.t('policy'),
        value: status.version
          ? page.t('pin') + ' · ' + status.version
          : page.t('auto'),
      },
      { label: page.t('required'), value: page.title(status.variant) },
    ]"
  />
  <InfoBar v-if="status.version" severity="info" :message="page.t('fixed')" />
  <InfoBar
    v-if="page.releases && !latest"
    severity="warning"
    :message="page.t('mismatch')"
  />
  <div class="actions">
    <button
      v-if="status.version"
      type="button"
      class="btn btn-primary"
      :disabled="page.locked() || !latest"
      @click="page.change('')"
    >
      {{ page.t("track") }}
    </button>
    <template v-else>
      <button
        type="button"
        class="btn btn-primary"
        :disabled="page.locked() || !page.releases?.hasUpdate"
        @click="page.change('', true)"
      >
        {{ page.t("update") }}
      </button>
      <button
        v-if="status.installed"
        type="button"
        class="btn"
        :disabled="page.locked()"
        @click="page.change(status.installed.tag)"
      >
        {{ page.t("policyPin") }}
      </button>
    </template>
    <button
      type="button"
      class="btn"
      :disabled="page.busy"
      @click="page.showBuilds()"
    >
      {{ page.t("choose") }}
    </button>
  </div>
  <SectionShell
    :title="page.t('versions')"
    :loading="page.loading"
    :has-content="!!page.releases"
  >
    <p class="caption">{{ page.t("releaseHint") }}</p>
    <div
      class="actions"
      role="search"
      @keydown.enter.prevent="lookup && page.history(search)"
    >
      <BaseInput
        class="search"
        type="search"
        :model-value="query"
        :placeholder="page.t('filter')"
        :aria-label="page.t('filter')"
        @update:model-value="(value) => (query = String(value ?? ''))"
      />
      <button
        v-if="lookup"
        type="button"
        @click="page.history(search)"
        class="btn"
        :disabled="page.loading || page.busy || !!page.error"
      >
        {{ page.t("lookup") }}
      </button>
    </div>
    <VersionEntryList
      :entries="entries"
      :source-key="'releases-' + search"
      scrollable
      :switchable="!status.running"
      :busy="page.locked()"
      :empty-text="page.t('empty')"
      @activate="(id) => page.change(id)"
    />
    <button
      v-if="page.releases?.more"
      type="button"
      class="btn"
      :disabled="page.loading || page.busy || !!page.error"
      @click="page.history()"
    >
      {{ page.t("more") }}
    </button>
  </SectionShell>
</template>
