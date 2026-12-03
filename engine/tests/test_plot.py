"""The timeline PNG is written without a display."""

from __future__ import annotations

from pathlib import Path

from tests.synthetic import synth_clicks

from nordlys_engine.analysis.pipeline import analyze_samples
from nordlys_engine.analysis.plot import write_timeline_plot

SAMPLE_RATE = 22050


def test_plot_png_has_a_header(tmp_path: Path) -> None:
    audio, _beats = synth_clicks(SAMPLE_RATE, 120.0, seconds=8.0)
    document = analyze_samples(
        audio,
        SAMPLE_RATE,
        feature_backend="numpy",
        beat_backend="autocorr",
    )
    document["path"] = str(tmp_path / "click.wav")
    dest = tmp_path / "timeline.png"
    write_timeline_plot(document, dest)
    header = dest.read_bytes()[:8]
    assert header == b"\x89PNG\r\n\x1a\n"
    assert dest.stat().st_size > 1000
