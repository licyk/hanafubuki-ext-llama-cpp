import { test, expect } from "bun:test";
import { manager } from "../src/shared/manager";

function setup(
  id: "releases" | "builds" | "models",
  pin = "",
  running = false,
) {
  const changes: unknown[] = [];
  const requests: unknown[] = [];
  const status = {
    installed: { tag: "b9999", variant: "cpu" },
    running,
    version: pin,
    variant: "",
  };
  const build = { tag: "b10000", variant: "cuda-13" };
  const first = { tag: build.tag, build };
  const client = {
    async call<T>(name: string, params?: any): Promise<T> {
      requests.push([name, params]);
      if (name === "models")
        return { running, selected: "a.gguf", rows: [] } as T;
      if (name === "download-model") return {taskId: "download-task"} as T;
      if (name === "status") return status as T;
      if (name === "builds")
        return {
          recommendation: build,
          rows: [
            { variant: "cuda-13", build },
            { variant: "cuda-12", build: null },
          ],
        } as T;
      if (params.tag)
        return {
          rows: [{ tag: params.tag, build }],
          more: false,
          latest: null,
          stale: false,
        } as T;
      if (params.page === 2)
        return {
          rows: [first, { tag: "b9999", build }],
          more: false,
          latest: null,
          stale: true,
        } as T;
      return {
        latest: build,
        rows: [first, { tag: "b9998", build: null }],
        hasUpdate: !pin,
        more: true,
        stale: false,
      } as T;
    },
    async updateInstance(values: unknown, mode?: string) {
      changes.push([values, mode]);
    },
    async openManagementSection(path: string) {
      requests.push(path);
    },
  };
  return { client, changes, requests, page: manager(id, client) };
}
test("numbered lookups and repeated page boundaries preserve the update target", async () => {
  const { page, requests, changes } = setup("releases");
  await page.refresh(true);
  await page.history("b8000");
  await page.history();
  expect(requests).toContainEqual(["releases", { page: 2 }]);
  expect(page.releases?.rows.map((r) => r.tag)).toEqual([
    "b10000",
    "b9998",
    "b8000",
    "b9999",
  ]);
  expect(page.releases?.stale).toBe(true);
  expect(page.releases?.more).toBe(false);
  expect(page.releases?.latest?.tag).toBe("b10000");
  await page.change("b9998");
  await page.change("", true);
  await page.change("b8000");
  expect(changes).toEqual([[{ version: "" }, "update"]]);
  expect(page.status?.installed?.tag).toBe("b9999");
});
test("pinned update stays disabled until an explicit change", async () => {
  const { page, changes } = setup("releases", "b9999");
  await page.refresh();
  await page.change("", true);
  await page.change("b10000");
  expect(changes).toEqual([[{ version: "b10000" }, "reinstall"]]);
});
test("restore tracking keeps the other dimension and uses reinstall", async () => {
  for (const [id, key] of [
    ["releases", "version"],
    ["builds", "variant"],
  ] as const) {
    const { page, changes } = setup(id, "b9999");
    await page.refresh();
    await page.change("");
    expect(changes).toEqual([[{ [key]: "" }, "reinstall"]]);
  }
});
test("unavailable files and running servers cannot start a change", async () => {
  for (const running of [true, false]) {
    const { page, changes } = setup("builds", "b9999", running);
    await page.refresh();
    await page.change("cuda-12");
    await page.change("cuda-13");
    expect(changes).toEqual(
      running ? [] : [[{ variant: "cuda-13" }, "reinstall"]],
    );
  }
});
test("a disconnected frame cannot submit stale data, and a cancelled request can be retried", async () => {
  const { page, changes, client } = setup("releases");
  const ongoing = page.refresh();
  page.disconnect();
  await ongoing;
  expect(page.status).toBeNull();
  await page.refresh();
  const submit = client.updateInstance;
  client.updateInstance = async () => {
    throw new Error("cancelled");
  };
  await page.change("b10000");
  expect(page.submitted).toBe(false);
  expect(page.actionError).toBe("cancelled");
  client.updateInstance = submit;
  await page.change("b9999");
  expect(changes).toEqual([[{ version: "b9999" }, "reinstall"]]);
});

test("models use maintenance calls and warn when removing the startup file", async () => {
  const { page, requests } = setup("models");
  await page.refresh();
  await page.manageModel({ path: "a.gguf" });
  expect(page.modelWarning).toBe(true);
  expect(requests).toContainEqual(["delete-model", { path: "a.gguf" }]);
  await page.refresh();
  const values = { hfRepo: "owner/name", hfFile: "folder/x.gguf" };
  await page.manageModel(values);
  expect(requests).toContainEqual(["download-model", values]);
  expect(page.downloadTaskId).toBe("download-task");
  await page.cancelModelDownload();
  expect(requests).toContainEqual(["cancel-download-model", {taskId:"download-task"}]);
  const active = setup("models", "", true);
  await active.page.refresh();
  await active.page.manageModel({ path: "a.gguf" });
  expect(active.requests).toHaveLength(1);
});
