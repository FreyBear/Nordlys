<script lang="ts">
  import { _ } from "svelte-i18n";
  import type { MonitorState } from "./monitor";

  let { state }: { state: MonitorState } = $props();
</script>

<section class="library nl-panel">
  <h2>{$_("library.title")}</h2>
  {#if state.connection === "open" && state.trackId}
    <p class="loaded mono">{$_("library.loaded", { values: { track: state.trackId } })}</p>
  {:else}
    <div class="empty nl-inset">
      <h3>{$_("library.emptyTitle")}</h3>
      <p>{$_("library.empty")}</p>
    </div>
  {/if}
  <p class="muted">{$_("library.analyze")}</p>
  <code class="mono">{$_("library.command")}</code>
</section>

<style>
  .library {
    max-width: 48rem;
    padding: 1rem 1.15rem;
  }

  h2 {
    margin: 0 0 0.75rem;
    font-size: 1rem;
  }

  .empty {
    margin: 0.85rem 0;
    padding: 0.9rem 1rem;
    border-style: dashed;
  }

  h3 {
    margin: 0 0 0.35rem;
    font-size: 0.92rem;
  }

  .loaded {
    font-size: 0.95rem;
    color: var(--nl-cyan);
  }

  .muted {
    color: var(--nl-muted);
    font-size: 0.85rem;
  }

  code {
    display: block;
    margin-top: 0.5rem;
    padding: 0.55rem 0.75rem;
    overflow-x: auto;
    border-radius: var(--nl-radius-sm);
    background: var(--nl-void);
    border: 1px solid var(--nl-border);
    color: #67e8f9;
    font-size: 0.8rem;
  }
</style>
