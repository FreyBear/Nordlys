"""Model tests. Skipped unless the analysis extra is installed.

Importing Beat This! or Demucs downloads weights on first use, so CI (which
does not install the extra) never reaches the assertions.
"""

from __future__ import annotations

import pytest

from nordlys_engine.analysis.beats import track_beats
from nordlys_engine.analysis.features import extract_features
from nordlys_engine.analysis.structure import detect_structure
from tests.synthetic import synth_buildup_drop, synth_clicks

pytest.importorskip("numpy")


@pytest.mark.heavy
def test_beat_this_returns_times_on_clicks() -> None:
    pytest.importorskip("beat_this")
    pytest.importorskip("torch")
    sample_rate = 22050
    audio, _beats = synth_clicks(sample_rate, 120.0, seconds=8.0)
    curves = extract_features(audio, sample_rate, backend="numpy")
    grid = track_beats(audio, sample_rate, curves, backend="beat_this", device="cpu")
    assert grid.source == "beat_this"
    ordered = all(
        grid.beats_s[index] <= grid.beats_s[index + 1] for index in range(len(grid.beats_s) - 1)
    )
    assert ordered
    if grid.bpm is not None:
        assert 60.0 <= grid.bpm <= 200.0


@pytest.mark.heavy
def test_librosa_frontend_finds_the_synthetic_drop() -> None:
    pytest.importorskip("librosa")
    sample_rate = 22050
    audio, fixture = synth_buildup_drop(sample_rate)
    curves = extract_features(audio, sample_rate, backend="librosa")
    assert curves.backend == "librosa"
    structure = detect_structure(curves, beat_period_s=0.5)
    drops = [event.time_s for event in structure.events if event.label == "drop"]
    assert drops
    assert min(abs(found - fixture.drop_s) for found in drops) <= 0.35


@pytest.mark.heavy
def test_demucs_package_exposes_the_separator_api() -> None:
    demucs = pytest.importorskip("demucs")
    separator = pytest.importorskip("demucs.api")
    assert demucs is not None
    assert hasattr(separator, "Separator")
