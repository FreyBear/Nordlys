"""BPM and downbeat checks on synthetic clicks. No model download."""

from __future__ import annotations

import numpy as np
import pytest

from nordlys_engine.analysis.beats import BeatGrid, track_beats
from nordlys_engine.analysis.features import extract_features
from nordlys_engine.analysis.structure import choose_phrase_bars, detect_structure
from tests.synthetic import synth_clicks

SAMPLE_RATE = 22050


@pytest.mark.parametrize("bpm", [90.0, 100.0, 120.0, 128.0, 140.0])
def test_autocorr_bpm_is_within_one(bpm: float) -> None:
    audio, _true_beats = synth_clicks(SAMPLE_RATE, bpm, seconds=16.0)
    curves = extract_features(audio, SAMPLE_RATE, backend="numpy")
    grid = track_beats(audio, SAMPLE_RATE, curves, backend="autocorr")
    assert grid.source == "autocorr"
    assert grid.bpm is not None
    assert grid.bpm == pytest.approx(bpm, abs=1.0)
    assert _hit_rate(_true_beats, grid.beats_s, tolerance_s=0.04) >= 0.9


def test_downbeats_follow_accents() -> None:
    audio, true_beats = synth_clicks(SAMPLE_RATE, 120.0, seconds=16.0, accent_every=4)
    true_downbeats = true_beats[::4]
    curves = extract_features(audio, SAMPLE_RATE, backend="numpy")
    grid = track_beats(audio, SAMPLE_RATE, curves, backend="autocorr")
    assert grid.downbeats_s
    assert _hit_rate(true_downbeats, grid.downbeats_s, tolerance_s=0.05) >= 0.85
    structure = detect_structure(
        curves,
        downbeats_s=grid.downbeats_s,
        beat_period_s=60.0 / 120.0,
    )
    assert structure.phrase_bars == 8
    assert structure.phrases
    assert structure.phrases[0].bars == 8


def test_half_gain_does_not_change_bpm() -> None:
    audio, _true_beats = synth_clicks(SAMPLE_RATE, 120.0, seconds=16.0)
    quiet = (np.asarray(audio, dtype=np.float32) * 0.25).astype(np.float32)
    loud_grid = _grid(audio)
    quiet_grid = _grid(quiet)
    assert loud_grid.bpm == quiet_grid.bpm
    assert _hit_rate(loud_grid.beats_s, quiet_grid.beats_s, tolerance_s=0.03) >= 0.9


def test_phrase_length_can_prefer_sixteen_bars() -> None:
    energy = np.zeros(32, dtype=np.float64)
    energy[::16] = 1.0
    assert choose_phrase_bars(energy) == 16
    assert choose_phrase_bars(np.ones(12, dtype=np.float64)) == 8
    assert choose_phrase_bars(np.ones(5, dtype=np.float64)) == 4


def test_short_audio_has_no_bpm() -> None:
    audio = np.zeros(SAMPLE_RATE, dtype=np.float32)
    curves = extract_features(audio, SAMPLE_RATE, backend="numpy")
    grid = track_beats(audio, SAMPLE_RATE, curves, backend="autocorr")
    assert grid.bpm is None
    assert grid.beats_s == ()


def _grid(audio: np.ndarray) -> BeatGrid:
    curves = extract_features(audio, SAMPLE_RATE, backend="numpy")
    return track_beats(audio, SAMPLE_RATE, curves, backend="autocorr")


def _hit_rate(
    expected: list[float] | tuple[float, ...],
    actual: tuple[float, ...],
    tolerance_s: float,
) -> float:
    if not expected:
        return 1.0
    hits = sum(any(abs(target - found) <= tolerance_s for found in actual) for target in expected)
    return hits / len(expected)
