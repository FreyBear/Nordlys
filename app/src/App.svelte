<script lang="ts">
  const engineStatus = "Phase 0 shell. The engine is not connected.";
</script>

<main>
  <h1>Nordlys</h1>
  <p>{engineStatus}</p>
</main>

<style>
  :global(:root) {
    color-scheme: light dark;
    font-family: sans-serif;
    line-height: 1.5;
  }

  :global(body) {
    margin: 0;
  }

  main {
    max-width: 40rem;
    margin: 4rem auto;
    padding: 0 1.5rem;
  }
</style>
