<script lang="ts">
  import { _ } from "svelte-i18n";
  import type { MonitorState } from "./monitor";

  let { state }: { state: MonitorState } = $props();
</script>

<section class="library">
  <h2>{$_("library.title")}</h2>
  {#if state.connection === "open" && state.trackId}
    <p class="loaded">{$_("library.loaded", { values: { track: state.trackId } })}</p>
  {:else}
    <div class="empty">
      <h3>{$_("library.emptyTitle")}</h3>
      <p>{$_("library.empty")}</p>
    </div>
  {/if}
  <p>{$_("library.analyze")}</p>
  <code>{$_("library.command")}</code>
</section>

<style>
  .library {
    max-width: 40rem;
  }

  .empty {
    margin: 1rem 0;
    padding: 1rem 1.1rem;
    border: 1px dashed #3c465c;
    border-radius: 0.6rem;
    background: #171c28;
  }

  h3 {
    margin: 0 0 0.35rem;
  }

  .loaded {
    font-size: 1.05rem;
  }

  code {
    display: block;
    margin-top: 0.5rem;
    padding: 0.6rem 0.75rem;
    overflow-x: auto;
    border-radius: 0.4rem;
    background: #0e121a;
  }
</style>
