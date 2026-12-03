/** English by default, Norwegian bokmål as the other language. ADR-033. */

import { addMessages, init, locale } from "svelte-i18n";
import en from "./i18n/en.json";
import nb from "./i18n/nb.json";

export const LOCALE_KEY = "nordlys.locale";

addMessages("en", en);
addMessages("nb", nb);

function storedLocale(): "en" | "nb" {
  if (typeof localStorage === "undefined") {
    return "en";
  }
  return localStorage.getItem(LOCALE_KEY) === "nb" ? "nb" : "en";
}

init({
  fallbackLocale: "en",
  initialLocale: storedLocale(),
});

export function setLocale(next: "en" | "nb"): void {
  locale.set(next);
  if (typeof localStorage !== "undefined") {
    localStorage.setItem(LOCALE_KEY, next);
  }
}
