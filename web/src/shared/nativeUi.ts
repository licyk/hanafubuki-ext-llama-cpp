import type { Component } from "vue";
/** 0.5.0 publishes the full shared UI bundle at runtime, while its typed
 * package exports only a subset. Consume the actual host implementation. */
const runtime = (globalThis as unknown as {__hanafubukiRuntime?: {ui: Record<string, unknown>}}).__hanafubukiRuntime?.ui;
function component(name:string): Component {
  const value = runtime?.[name];
  if (!value) throw new Error("Missing host UI: " + name);
  return value as Component;
}
export const AsyncRegion = component("AsyncRegion");
export const InfoBar = component("InfoBar");
export const DetailSummary = component("DetailSummary");
export const DescriptionList = component("DescriptionList");
export const StatusBadge = component("StatusBadge");
export const BaseCollapsible = component("BaseCollapsible");
export const SectionShell = component("SectionShell");
export const VersionEntryList = component("VersionEntryList");
export const RefreshButton = component("RefreshButton");
export const UpdateHint = component("UpdateHint");
export const BaseInput = component("BaseInput");
export const ConfirmDialog = component("ConfirmDialog");
export const SettingsGroup = component("SettingsGroup");
export const SettingsRow = component("SettingsRow");
export const ExtensionIcon = component("ExtensionIcon");
export const BaseDropdown = component("BaseDropdown");
export const PanelHeader = component("PanelHeader");
export const useDeferredPresence = runtime?.useDeferredPresence as <T>(source:()=>T|null|undefined|false, clear?:()=>void)=>{present:boolean;open:boolean;value:T|null;closed():void};
