<script lang="ts">
  import { locale, _ } from "svelte-i18n";
  import { setLocale } from "./i18n";

  const current = $derived($locale === "nb" ? "nb" : "en");

  function onLanguage(event: Event): void {
    const target = event.currentTarget;
    if (!(target instanceof HTMLSelectElement)) {
      return;
    }
    setLocale(target.value === "nb" ? "nb" : "en");
  }
</script>

<h2>{$_("settings.title")}</h2>
<label>
  {$_("settings.language")}
  <select value={current} onchange={onLanguage}>
    <option value="en">{$_("settings.english")}</option>
    <option value="nb">{$_("settings.norwegian")}</option>
  </select>
</label>
<p>{$_("settings.note")}</p>

<style>
  label {
    display: flex;
    gap: 0.75rem;
    align-items: center;
    margin: 1rem 0;
  }

  select {
    font: inherit;
  }
</style>
