import en from "../../../locales/en.json";
import zh from "../../../locales/zh.json";

export type Key = keyof typeof en.frame;
export function translate(locale: string, key: Key, value?: string) {
  const text = (locale.startsWith("zh") ? zh : en).frame[key];
  return value === undefined ? text : text.replace("{value}", value);
}
export const message = (error: unknown) =>
  error instanceof Error ? error.message : String(error);

export type InfoKey = keyof typeof en.status;
export function info(locale: string, key: InfoKey) {
  return (locale.startsWith("zh") ? zh : en).status[key];
}
export function variantTitle(locale: string, name: string) {
  const variants = (locale.startsWith("zh") ? zh : en).variants;
  return variants[name.replace("-", "") as keyof typeof variants] || name;
}
