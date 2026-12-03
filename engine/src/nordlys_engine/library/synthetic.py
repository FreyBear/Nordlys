"""Author a regular grid for tests and the demo player.

This is not a beat detector. Times follow ``round(index * 60_000 / bpm)``
so a 120 BPM grid lands on exact 500 ms steps and other tempos land on
integer milliseconds.
"""

from __future__ import annotations

import array

from nordlys_engine.library.model import (
    Analysis,
    BeatMark,
    EnergyMark,
    SectionMark,
    bar_duration_ms,
)

SYNTHETIC_TRACK_ID = "synthetic:grid"
OUTPUT_CHANNELS = 2


def build_synthetic_analysis(
    *,
    track_id: str = SYNTHETIC_TRACK_ID,
    title: str = "Synthetic grid",
    bpm: float = 120.0,
    bars: int = 32,
    beats_per_bar: int = 4,
    phrase_bars: int = 8,
    drop_bar: int = 17,
    sample_rate: int = 48_000,
    analysis_version: str = "synthetic/0",
) -> Analysis:
    """Build a 4-section grid: intro, buildup, drop, outro.

    ``drop_bar`` is 1-based. The drop lasts ``phrase_bars`` bars when it
    fits, and the outro fills the rest. Energy is 0.2 in the intro, rises
    across the buildup, holds 1.0 on the drop and falls to 0.4 in the outro.
    """
    if bars < 1 or drop_bar < 1 or drop_bar > bars:
        raise ValueError("drop_bar must lie inside the track")
    if phrase_bars < 1 or beats_per_bar < 1 or bpm <= 0 or sample_rate <= 0:
        raise ValueError("grid parameters must be positive")
    duration_ms = round(bars * beats_per_bar * 60_000 / bpm)
    beats: list[BeatMark] = []
    for index in range(bars * beats_per_bar):
        beats.append(
            BeatMark(
                time_ms=round(index * 60_000 / bpm),
                beat_in_bar=index % beats_per_bar + 1,
                bar=index // beats_per_bar + 1,
            )
        )
    bar_ms = bar_duration_ms(bpm, beats_per_bar)

    def at(bar: int) -> int:
        return (bar - 1) * bar_ms

    drop_end_bar = min(bars + 1, drop_bar + phrase_bars)
    intro_end = min(drop_bar, phrase_bars + 1)
    sections = [
        SectionMark(at(1), at(intro_end), "intro", 1.0),
        SectionMark(at(intro_end), at(drop_bar), "buildup", 1.0),
        SectionMark(at(drop_bar), at(drop_end_bar), "drop", 1.0),
    ]
    if drop_end_bar <= bars:
        sections.append(SectionMark(at(drop_end_bar), duration_ms, "outro", 1.0))
    sections = [section for section in sections if section.end_ms > section.start_ms]

    energy = tuple(
        EnergyMark(time_ms=at(bar), level=_level(bar, drop_bar, drop_end_bar, intro_end))
        for bar in range(1, bars + 1)
    )
    return Analysis(
        track_id=track_id,
        title=title,
        duration_ms=duration_ms,
        sample_rate=sample_rate,
        channels=OUTPUT_CHANNELS,
        analysis_version=analysis_version,
        bpm=bpm,
        beats_per_bar=beats_per_bar,
        phrase_bars=phrase_bars,
        beats=tuple(beats),
        sections=tuple(sections),
        energy=energy,
    )


def stereo_clicks(analysis: Analysis, *, amplitude: float = 0.2) -> array.array[float]:
    """Silence with a 5 ms decay click on every stored beat. Nothing is read from disk."""
    frames = analysis.duration_ms * analysis.sample_rate // 1000
    samples: array.array[float] = array.array("f", [0.0] * (frames * OUTPUT_CHANNELS))
    click_frames = max(1, int(0.005 * analysis.sample_rate))
    for beat in analysis.beats:
        start = beat.time_ms * analysis.sample_rate // 1000
        for offset in range(click_frames):
            index = (start + offset) * OUTPUT_CHANNELS
            if index + 1 >= len(samples):
                break
            value = amplitude * (1.0 - offset / click_frames)
            samples[index] = value
            samples[index + 1] = value
    return samples


def _level(bar: int, drop_bar: int, drop_end_bar: int, intro_end: int) -> float:
    if bar < intro_end:
        return 0.2
    if bar < drop_bar:
        span = max(1, drop_bar - intro_end)
        return round(0.2 + (bar - intro_end) * (0.6 / span), 4)
    if bar < drop_end_bar:
        return 1.0
    return 0.4
