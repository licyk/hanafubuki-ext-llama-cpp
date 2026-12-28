<script setup lang="ts">
import { computed, ref } from "vue";
import {
  BaseInput,
  InfoBar,
  RefreshButton,
  SectionShell,
  UpdateHint,
  VersionEntryList,
} from "@hanafubuki/extension-sdk/ui";
import type { Page } from "../../shared/manager";
import Icon from "../../shared/Icon.vue";
const props = defineProps<{ page: Page }>();
const query = ref("");
const search = computed(() => query.value.trim().toLowerCase());
const status = computed(() => props.page.status);
const latest = computed(() => props.page.releases?.latest);
const contentReady = computed(() => !!(props.page.status && props.page.releases));
const entries = computed(() =>
  (props.page.releases?.rows ?? [])
    .filter((item) => item.tag.includes(search.value))
    .map((item) => ({
      id: item.tag,
      isCurrent: item.tag === props.page.status?.installed?.tag,
      badges: [
        item.tag === props.page.releases?.latest?.tag
          ? props.page.t("latestBadge")
          : "",
        item.tag === props.page.status?.version ? props.page.t("pin") : "",
      ].filter((badge): badge is string => !!badge),
      switchTitle: props.page.t("switchTo", item.tag),
      disabledReason: item.build ? undefined : props.page.t("missing"),
    })),
);
const lookup = computed(
  () =>
    /^b[0-9]+$/.test(search.value) &&
    !entries.value.some((item) => item.id === search.value),
);
const updateHint = computed(() =>
  props.page.releases?.hasUpdate
    ? props.page.t("updateHint", props.page.t("update"))
    : "",
);
const canUpdate = computed(
  () =>
    !props.page.locked() &&
    !props.page.status?.version &&
    !!props.page.releases?.hasUpdate &&
    !!props.page.releases?.latest,
);
</script>
<template>
  <SectionShell
    :title="page.t('versions')"
    :help="page.t('versionHelp')"
    :loading="page.loading"
    :error="page.error"
    :has-content="contentReady"
    @retry="page.refresh(true)"
  >
    <template #hint>
      <UpdateHint
        v-if="page.releases?.hasUpdate"
        :text="updateHint"
        :label="page.t('versionUpdateAvailable')"
      />
    </template>
    <template #actions>
      <RefreshButton
        :busy="page.loading"
        :disabled="page.busy || page.submitted"
        :label="page.t('refresh')"
        @click="page.refresh(true)"
      />
      <button
        type="button"
        class="btn"
        :disabled="page.busy"
        @click="page.showBuilds()"
      >
        <Icon name="cpu" :size="16" />
        {{ page.t("choose") }}
      </button>
      <button
        v-if="status?.version"
        type="button"
        class="btn"
        :disabled="page.locked() || !latest"
        @click="page.change('')"
      >
        {{ page.t("track") }}
      </button>
      <button
        v-else-if="status?.installed"
        type="button"
        class="btn"
        :disabled="page.locked()"
        @click="page.change(status.installed.tag)"
      >
        {{ page.t("policyPin") }}
      </button>
      <button
        type="button"
        class="btn btn-primary"
        :disabled="!canUpdate"
        @click="page.change('', true)"
      >
        <Icon name="circle-arrow-up" :size="16" />
        {{ page.t("update") }}
      </button>
    </template>
    <div class="version-fill">
      <dl class="kv-grid">
        <div>
          <dt>{{ page.t("currentVersion") }}</dt>
          <dd class="mono">{{ status?.installed?.tag ?? "—" }}</dd>
        </div>
        <div>
          <dt>{{ page.t("latestVersion") }}</dt>
          <dd class="mono">{{ latest?.tag ?? "—" }}</dd>
        </div>
        <div>
          <dt>{{ page.t("availableVersions") }}</dt>
          <dd>{{ page.releases ? page.releases.rows.length : "—" }}</dd>
        </div>
      </dl>
      <InfoBar
        severity="error"
        :open="!!page.actionError"
        :message="page.actionError"
      />
      <InfoBar
        :severity="status?.serverPresent ? 'info' : 'warning'"
        :open="!!status && !status.installed"
        :message="
          page.info(status?.serverPresent ? 'untrackedHelp' : 'incomplete')
        "
      />
      <InfoBar severity="info" :open="!!status?.running" :message="page.t('stop')" />
      <InfoBar
        severity="warning"
        :open="!!page.releases?.stale"
        :message="page.info('offline')"
      />
      <InfoBar
        severity="warning"
        :open="!!page.releases && !page.releases.latest"
        :message="page.t('mismatch')"
      />
      <section class="version-history-section">
        <h4>{{ page.t("versions") }}</h4>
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
            class="btn"
            :disabled="page.loading || page.busy || !!page.error"
            @click="page.history(search)"
          >
            {{ page.t("lookup") }}
          </button>
        </div>
        <VersionEntryList
          :entries="entries"
          :source-key="'releases-' + search"
          :switchable="!status?.running"
          :busy="page.busy || page.submitted || page.loading || !!page.error"
          fill
          :empty-text="search ? page.t('empty') : page.t('noVersions')"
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
      </section>
    </div>
  </SectionShell>
</template>

<style scoped>
.kv-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-3) var(--space-5);
}
.kv-grid div {
  min-width: 0;
}
.kv-grid dt {
  color: var(--text-secondary);
  font: var(--type-caption-strong);
}
.kv-grid dd {
  margin-top: var(--space-1);
  font-size: var(--font-size-body);
  line-height: var(--line-height-body);
  overflow-wrap: anywhere;
  user-select: text;
}

.version-fill {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  gap: var(--space-3);
  min-height: 0;
}
.version-history-section {
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  gap: var(--space-2);
  min-width: 0;
  min-height: 0;
  margin-top: var(--space-3);
}
.version-history-section h4 {
  font: var(--type-body-strong);
}
</style>
