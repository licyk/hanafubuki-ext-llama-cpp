<script setup lang="ts">
import { computed, ref } from "vue";
import {
  DetailSummary,
  DescriptionList,
  StatusBadge,
  InfoBar,
  BaseCollapsible,
  SectionShell,
  VersionEntryList,
} from "../../shared/nativeUi";
import type { Page } from "../../shared/manager";
import type { Status } from "../../shared/contracts";
const props = defineProps<{ page: Page; status: Status }>();
const expanded = ref(false);
const recommended = computed(() => props.page.builds?.recommendation);
const entries = computed(() =>
  (props.page.builds?.rows ?? []).map((row) => ({
    id: row.variant,
    isCurrent: row.variant === props.status.installed?.variant,
    badges: [
      props.page.title(row.variant),
      ...(row.variant === props.status.installed?.variant
        ? [props.status.installed.tag]
        : row.build
          ? [row.build.tag]
          : []),
      ...(row.variant === props.status.variant ? [props.page.t("pin")] : []),
      ...(row.variant === recommended.value?.variant
        ? [props.page.t("recommended")]
        : []),
    ],
    switchTitle: props.page.t("switchTo", props.page.title(row.variant)),
    disabledReason: row.build ? undefined : props.page.t("missing"),
  })),
);
const files = computed(() => {
  const { installed } = props.status;
  const next = recommended.value;
  const rows = [
    { label: props.page.t("archive"), value: installed?.asset },
    { label: "SHA-256", value: installed?.sha256 },
    { label: props.page.t("runtime"), value: installed?.runtime },
    { label: "SHA-256", value: installed?.runtimeSha256 },
    { label: props.page.t("installedAt"), value: installed?.installedAt },
    { label: props.page.t("download"), value: next?.asset.name },
    { label: props.page.t("runtime"), value: next?.cudart?.name },
    { label: props.page.t("modelRoot"), value: props.status.modelPath },
  ];
  return rows.flatMap(({ label, value }) => (value ? [{ label, value }] : []));
});
</script>
<template>
  <DetailSummary :title="page.t('hardware')" :description="status.platform">
    <template #badges>
      <StatusBadge v-if="status.installed" tone="accent">{{
        status.installed.tag
      }}</StatusBadge>
      <StatusBadge :tone="status.variant ? 'warning' : 'neutral'">{{
        status.variant
          ? page.t("pin") + " · " + page.title(status.variant)
          : page.t("auto")
      }}</StatusBadge>
    </template>
  </DetailSummary>
  <DescriptionList
    class="fact"
    :rows="[
      {
        label: page.t('device'),
        value:
          status.device.names.join(' · ') ||
          status.device.category.toUpperCase(),
      },
      ...(status.device.cuda
        ? [{ label: page.t('driver'), value: String(status.device.cuda) }]
        : []),
      {
        label: page.t('actual'),
        value: status.installed?.variant
          ? page.title(status.installed.variant)
          : '—',
      },
      {
        label: page.t('recommended'),
        value: recommended
          ? page.title(recommended.variant) + ' · ' + recommended.tag
          : page.loading
            ? '…'
            : '—',
      },
    ]"
  />
  <InfoBar
    v-if="recommended"
    severity="info"
    :message="page.t(recommended.reason)"
  />
  <InfoBar
    v-if="
      page.builds &&
      (!recommended ||
        (status.variant &&
          !page.builds.rows.find((row) => row.variant === status.variant)
            ?.build))
    "
    severity="warning"
    :message="page.t('mismatch')"
  />
  <div v-if="status.variant" class="actions">
    <button
      type="button"
      class="btn btn-primary"
      :disabled="page.locked() || !recommended"
      @click="page.change('')"
    >
      {{ page.t("restore") }}
    </button>
  </div>
  <template v-else>
    <p
      v-if="recommended && recommended.variant !== status.installed?.variant"
      class="caption"
    >
      {{ page.t("autoChanged") }}
    </p>
    <div class="actions">
      <button
        v-if="recommended && recommended.variant !== status.installed?.variant"
        type="button"
        class="btn btn-primary"
        :disabled="page.locked()"
        @click="page.change('')"
      >
        {{ page.t("apply") }}
      </button>
      <button
        v-if="status.installed?.variant"
        type="button"
        class="btn"
        :disabled="
          page.locked() ||
          !page.builds?.rows.some(
            (row) => row.variant === status.installed?.variant && row.build,
          )
        "
        @click="page.change(status.installed.variant)"
      >
        {{ page.t("buildPin") }}
      </button>
    </div>
  </template>
  <BaseCollapsible v-model="expanded">
    <template #summary>{{ page.t("files") }}</template>
    <DescriptionList class="fact" :rows="files" />
  </BaseCollapsible>
  <SectionShell
    :title="page.t('builds')"
    :loading="page.loading"
    :has-content="!!page.builds"
  >
    <VersionEntryList
      :entries="entries"
      :source-key="'builds-' + status.version"
      :switchable="!status.running"
      :busy="page.locked()"
      :empty-text="page.t('missing')"
      @activate="(id: string) => page.change(id)"
    />
  </SectionShell>
</template>
