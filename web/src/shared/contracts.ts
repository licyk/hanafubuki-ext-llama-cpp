import type { Key } from "./text";

export interface Installed {
  tag: string;
  variant: string;
  asset?: string;
  runtime?: string | null;
  sha256?: string | null;
  runtimeSha256?: string | null;
  installedAt?: string;
}
export interface Status {
  installed: Installed | null;
  serverPresent: boolean;
  version: string;
  variant: string;
  running: boolean;
  platform: string;
  device: { category: string; names: string[]; cuda: number; failed: boolean };
  modelSource: string;
  modelPath: string;
  models: number;
}
export interface Selection {
  tag: string;
  variant: string;
  reason: Key;
  asset: { name: string };
  cudart: { name: string } | null;
}
export interface Releases {
  latest: Selection | null;
  rows: { tag: string; date: string | null; build: Selection | null }[];
  hasUpdate: boolean;
  more: boolean;
  stale: boolean;
}
export interface Builds {
  recommendation: Selection | null;
  rows: { variant: string; build: Selection | null }[];
  stale: boolean;
}

export interface Models {
  path: string;
  running: boolean;
  selected: string | null;
  downloadTaskId?: string | null;
  rows: { name: string; size: number; modified: number }[];
}
