<script lang="ts">
  import { locale, _ } from "svelte-i18n";
  import { setLocale } from "./i18n";

  let {
    url,
    onReconnect,
  }: {
    url: string;
    onReconnect: (url: string) => void;
  } = $props();

  let draft = $state<string | null>(null);
  const current = $derived($locale === "nb" ? "nb" : "en");
  const shown = $derived(draft ?? url);

  function onLanguage(event: Event): void {
    const target = event.currentTarget;
    if (!(target instanceof HTMLSelectElement)) {
      return;
    }
    setLocale(target.value === "nb" ? "nb" : "en");
  }

  function onUrl(event: Event): void {
    const target = event.currentTarget;
    if (target instanceof HTMLInputElement) {
      draft = target.value;
    }
  }

  function reconnect(): void {
    const next = shown.trim();
    if (next !== "") {
      draft = null;
      onReconnect(next);
    }
  }
</script>

<section class="settings">
  <h2>{$_("settings.title")}</h2>
  <label>
    {$_("settings.language")}
    <select value={current} onchange={onLanguage}>
      <option value="en">{$_("settings.english")}</option>
      <option value="nb">{$_("settings.norwegian")}</option>
    </select>
  </label>
  <p>{$_("settings.note")}</p>
  <label>
    {$_("settings.address")}
    <input value={shown} spellcheck="false" oninput={onUrl} />
  </label>
  <button type="button" disabled={shown.trim() === ""} onclick={reconnect}>{$_("settings.reconnect")}</button>
  <p>{$_("settings.engineNote")}</p>
</section>

<style>
  .settings {
    max-width: 40rem;
  }

  label {
    display: flex;
    gap: 0.75rem;
    align-items: center;
    margin: 1rem 0 0.4rem;
  }

  input {
    flex: 1;
    padding: 0.35rem 0.5rem;
  }

  select {
    font: inherit;
  }
</style>
