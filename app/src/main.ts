const ENGINE_STATUS = "Phase 0 shell. The engine is not connected.";

function renderStatus(): void {
  const status = document.querySelector<HTMLElement>("#engine-status");
  if (status === null) {
    return;
  }
  status.textContent = ENGINE_STATUS;
}

window.addEventListener("DOMContentLoaded", () => {
  renderStatus();
});
