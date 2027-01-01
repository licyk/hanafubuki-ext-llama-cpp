import { reactive, shallowRef } from "vue";

import type { PageId } from "../app/pages";
import type { Status, Releases, Builds, Models } from "./contracts";
import {
  translate,
  info,
  message,
  variantTitle,
  type Key,
  type InfoKey,
} from "./text";

interface Client {
  call<T>(method:string, params?:Record<string,unknown>):Promise<T>;
  updateInstance(values:Record<string,unknown>, mode?:"update"|"reinstall"):Promise<void>;
  openManagementSection(path:string):Promise<void>;
}

export function manager(id: PageId, client: Client) {
  let generation = 0;
  let number = 1;
  const page = reactive({
    id,
    locale: "en",
    compact: false,
    loading: true,
    busy: false,
    error: "",
    actionError: "",
    submitted: false,
    models: shallowRef<Models | null>(null),
    modelWarning: false,
    downloadTaskId: "",
    modelDeleted: false,
    status: shallowRef<Status | null>(null),
    releases: shallowRef<Releases | null>(null),
    builds: shallowRef<Builds | null>(null),
    t: (key: Key, value?: string): string => translate(page.locale, key, value),
    info: (key: InfoKey): string => info(page.locale, key),
    title: (name: string): string =>
      name ? variantTitle(page.locale, name) : page.t("auto"),
    locked: (): boolean =>
      !page.status ||
      page.status.running ||
      page.loading ||
      page.busy ||
      page.submitted ||
      !!page.error,
    async refresh(force = false) {
      const sequence = ++generation;
      page.loading = true;
      page.error = "";
      page.actionError = "";
      page.submitted = false;
      try {
        if (id === "models") {
          const inventory = await client.call<Models>("models");
          if (sequence === generation) {
            page.models = inventory;
            page.downloadTaskId = inventory.downloadTaskId || "";
            page.submitted = !!page.downloadTaskId;
            if (inventory.selected) page.modelWarning = false;
          }
          return;
        }
        const status = await client.call<Status>("status", { refresh: force });
        if (sequence !== generation) return;
        page.status = status;
        if (id === "releases") {
          const releases = await client.call<Releases>(id, {
            page: 1,
            refresh: force,
          });
          if (sequence !== generation) return;
          number = 1;
          page.releases = releases;
        } else {
          const builds = await client.call<Builds>(id, { refresh: force });
          if (sequence === generation) page.builds = builds;
        }
      } catch (error) {
        if (sequence === generation) page.error = message(error);
      } finally {
        if (sequence === generation) page.loading = false;
      }
    },
    disconnect(reason?: string | null) {
      generation++;
      page.loading = false;
      page.error = reason || page.t("off");
    },
    async act(action: () => Promise<void>) {
      if (page.busy) return;
      page.busy = true;
      page.actionError = "";
      try {
        await action();
      } catch (error) {
        page.actionError = message(error);
      } finally {
        page.busy = false;
      }
    },
    history(tag = "") {
      const current = page.releases;
      if (!current || page.loading || page.error || (!tag && !current.more))
        return;
      const sequence = generation;
      return page.act(async () => {
        const older = await client.call<Releases>(
          "releases",
          tag ? { tag } : { page: number + 1 },
        );
        if (sequence !== generation) return;
        const rows = new Map(
          [...current.rows, ...older.rows].map((item) => [item.tag, item]),
        );
        if (!tag) number++;
        page.releases = {
          ...current,
          rows: [...rows.values()],
          more: tag ? current.more : older.more,
          stale: current.stale || older.stale,
        };
      });
    },
    change(value: string, update = false) {
      const status = page.status;
      if (!status || page.locked()) return;
      if (update && (status.version || !page.releases?.hasUpdate || value))
        return;
      if (id === "releases") {
        if (
          value
            ? !page.releases?.rows.find((row) => row.tag === value)?.build &&
              value !== status.installed?.tag
            : !page.releases?.latest
        )
          return;
      } else if (
        value
          ? !page.builds?.rows.find((row) => row.variant === value)?.build
          : !page.builds?.recommendation
      )
        return;
      const values =
        id === "releases" ? { version: value } : { variant: value };
      return page.act(async () => {
        await client.updateInstance(values, update ? "update" : "reinstall");
        page.submitted = true;
      });
    },
    manageModel(
      request: { path: string } | { hfRepo: string; hfFile: string },
    ) {
      if (
        !page.models ||
        page.models.running ||
        page.busy ||
        page.loading ||
        page.error ||
        page.submitted
      )
        return;
      const selected = page.models.selected;
      return page.act(async () => {
        page.modelDeleted = false;
        if ("path" in request) {
          await client.call("delete-model", request);
          await page.refresh();
          page.modelWarning = selected === request.path;
          page.modelDeleted = true;
        } else {
          const result = await client.call<{taskId: string}>("download-model", request);
          page.downloadTaskId = result.taskId;
          page.submitted = true;
        }
      });
    },
    cancelModelDownload() {
      if (!page.downloadTaskId) return;
      return page.act(async () => {
        await client.call("cancel-download-model", {taskId: page.downloadTaskId});
        await page.refresh();
      });
    },
    showBuilds() {
      return page.act(() =>
        client.openManagementSection(
          "extension:io.github.licyk.llama-cpp:builds",
        ),
      );
    },
  });
  return page;
}
export type Page = ReturnType<typeof manager>;
