export const pages = ["releases", "builds", "models"] as const;
export type PageId = (typeof pages)[number];
