"""PNG timeline for a stored analysis document.

Matplotlib is imported here, not at package import, and the Agg backend is
selected so the export works over SSH and in CI.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nordlys_engine.analysis.errors import PlotUnavailable


def write_timeline_plot(document: dict[str, Any], dest: Path) -> None:
    """Write a timeline with beats, phrases, energy and structural sections."""
    try:
        import matplotlib
    except ImportError as exc:
        raise PlotUnavailable(
            "matplotlib is not installed, so the PNG timeline cannot be written. "
            'Install the analysis extra: python -m pip install -e "./engine[analysis]"'
        ) from exc
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    energy = document.get("energy") or {}
    times = list(energy.get("times_s") or [])
    total = list(energy.get("energy") or [])
    low = list(energy.get("low") or [])
    mid = list(energy.get("mid") or [])
    high = list(energy.get("high") or [])
    figure, axis = plt.subplots(figsize=(12, 4), constrained_layout=True)
    if times and total:
        axis.fill_between(times, total, color="#b0b0b0", alpha=0.45, label="energy", linewidth=0)
        axis.plot(times, low, color="#1f77b4", linewidth=1.0, label="low")
        axis.plot(times, mid, color="#ff7f0e", linewidth=1.0, label="mid")
        axis.plot(times, high, color="#2ca02c", linewidth=1.0, label="high")
    beats = list(document.get("beats_s") or [])
    if beats:
        axis.vlines(beats, 0.0, 1.0, colors="#9a9a9a", linewidth=0.4, label="beats")
    phrase_times = [phrase["start_s"] for phrase in document.get("phrases") or []]
    if phrase_times:
        axis.vlines(
            phrase_times,
            0.0,
            1.05,
            colors="#111111",
            linewidth=1.0,
            linestyles="dashed",
            label="phrases",
        )
    shades = {
        "buildup": ("#f4d35e", "build-up"),
        "breakdown": ("#7b68a6", "breakdown"),
        "drop": ("#e45756", "drop"),
    }
    used: set[str] = set()
    for section in document.get("sections") or []:
        label = str(section.get("label"))
        if label not in shades:
            continue
        color, name = shades[label]
        axis.axvspan(
            section["start_s"],
            section["end_s"],
            color=color,
            alpha=0.28,
            label=name if name not in used else None,
        )
        used.add(name)
    key = document.get("key") or {}
    camelot = key.get("camelot") if isinstance(key, dict) else None
    bpm = document.get("bpm")
    bpm_text = f"{bpm:.1f} BPM" if isinstance(bpm, (int, float)) else "BPM unknown"
    name = Path(str(document.get("path") or "audio")).name
    axis.set_title(f"{name}  {bpm_text}  {camelot or 'no key'}")
    axis.set_xlabel("seconds")
    axis.set_ylabel("relative energy")
    axis.set_ylim(0.0, 1.15)
    axis.legend(loc="upper right", fontsize=8, ncol=3)
    dest.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(dest, dpi=100)
    plt.close(figure)
