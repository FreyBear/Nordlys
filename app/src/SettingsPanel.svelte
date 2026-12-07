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

<section class="settings nl-panel">
  <h2>{$_("settings.title")}</h2>
  <label class="row nl-inset">
    <span>{$_("settings.language")}</span>
    <select value={current} onchange={onLanguage}>
      <option value="en">{$_("settings.english")}</option>
      <option value="nb">{$_("settings.norwegian")}</option>
    </select>
  </label>
  <p class="muted">{$_("settings.note")}</p>
  <label class="row nl-inset">
    <span>{$_("settings.address")}</span>
    <input class="mono" value={shown} spellcheck="false" oninput={onUrl} />
  </label>
  <button type="button" class="nl-btn-cyan" disabled={shown.trim() === ""} onclick={reconnect}>{$_("settings.reconnect")}</button>
  <p class="muted">{$_("settings.engineNote")}</p>
</section>

<style>
  .settings {
    max-width: 44rem;
    padding: 1rem 1.15rem;
    display: flex;
    flex-direction: column;
    gap: 0.65rem;
  }

  h2 {
    margin: 0;
    font-size: 1rem;
  }

  .row {
    display: flex;
    gap: 0.75rem;
    align-items: center;
    justify-content: space-between;
    padding: 0.6rem 0.75rem;
    font-size: 0.85rem;
  }

  input {
    flex: 1;
    max-width: 24rem;
    padding: 0.35rem 0.55rem;
  }

  select {
    font: inherit;
    padding: 0.3rem 0.55rem;
  }

  button {
    align-self: flex-start;
  }

  .muted {
    margin: 0;
    color: var(--nl-muted);
    font-size: 0.82rem;
  }
</style>
