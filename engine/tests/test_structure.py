"""Drop, build-up and breakdown checks on a synthetic track."""

from __future__ import annotations

import numpy as np

from nordlys_engine.analysis.features import extract_features
from nordlys_engine.analysis.structure import detect_structure
from tests.synthetic import synth_buildup_drop, synth_clicks

SAMPLE_RATE = 22050


def test_synthetic_drop_buildup_and_breakdown() -> None:
    audio, fixture = synth_buildup_drop(SAMPLE_RATE)
    curves = extract_features(audio, SAMPLE_RATE, backend="numpy")
    structure = detect_structure(curves, beat_period_s=60.0 / fixture.bpm)
    drops = [event.time_s for event in structure.events if event.label == "drop"]
    assert drops, f"no drop in sections={structure.sections}"
    assert min(abs(found - fixture.drop_s) for found in drops) <= 0.25
    buildups = [section for section in structure.sections if section.label == "buildup"]
    assert buildups, f"no build-up in sections={structure.sections}"
    buildup = min(buildups, key=lambda section: abs(section.end_s - fixture.drop_s))
    assert abs(buildup.end_s - fixture.drop_s) <= 0.3
    assert abs(buildup.start_s - fixture.buildup[0]) <= 1.0
    breakdowns = [section for section in structure.sections if section.label == "breakdown"]
    assert breakdowns, f"no breakdown in sections={structure.sections}"
    overlaps = [
        _overlap(section.start_s, section.end_s, *fixture.breakdown) for section in breakdowns
    ]
    assert any(overlap >= 1.0 for overlap in overlaps)


def test_steady_groove_is_not_a_drop() -> None:
    audio, _beats = synth_clicks(SAMPLE_RATE, 120.0, seconds=12.0)
    curves = extract_features(audio, SAMPLE_RATE, backend="numpy")
    structure = detect_structure(curves, beat_period_s=0.5)
    assert [event for event in structure.events if event.label == "drop"] == []


def test_silence_has_no_sections_with_events() -> None:
    audio = np.zeros(SAMPLE_RATE * 6, dtype=np.float32)
    curves = extract_features(audio, SAMPLE_RATE, backend="numpy")
    structure = detect_structure(curves)
    assert structure.events == ()


def test_drop_time_is_stable_when_gain_changes() -> None:
    audio, fixture = synth_buildup_drop(SAMPLE_RATE)
    quiet = np.asarray(audio, dtype=np.float32) * 0.2
    loud = _drops(audio)
    soft = _drops(quiet)
    assert loud and soft
    assert abs(loud[0] - soft[0]) <= 0.05
    assert abs(loud[0] - fixture.drop_s) <= 0.25


def _drops(audio: np.ndarray) -> list[float]:
    curves = extract_features(np.asarray(audio, dtype=np.float32), SAMPLE_RATE, backend="numpy")
    structure = detect_structure(curves, beat_period_s=0.5)
    return [event.time_s for event in structure.events if event.label == "drop"]


def _overlap(start: float, end: float, other_start: float, other_end: float) -> float:
    return max(0.0, min(end, other_end) - max(start, other_start))
