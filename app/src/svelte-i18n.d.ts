/** svelte-i18n 4 ships without type declarations. */
declare module "svelte-i18n" {
  import type { Readable, Writable } from "svelte/store";

  export const locale: Writable<string | null | undefined>;
  export const _: Readable<
    (key: string, options?: { values?: Record<string, string | number> }) => string
  >;
  export function init(options: { fallbackLocale: string; initialLocale: string }): void;
  export function addMessages(locale: string, messages: object): void;
}
