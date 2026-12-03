"""In-memory view of one ``analysis/0.1`` document.

This is not a second database. :func:`nordlys_engine.timeline.from_analysis.analysis_from_document`
builds it from the Phase 1 SQLite document.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BeatMark:
    """One beat, with its place in the bar and the phrase."""

    time_ms: int
    beat_in_bar: int
    bar: int
    phrase_bar: int
    phrase: int


@dataclass(frozen=True)
class PhraseMark:
    """A phrase as stored by the analysis."""

    time_ms: int
    phrase: int
    bar: int
    bars: int


@dataclass(frozen=True)
class SectionMark:
    """A named span such as ``intro``, ``buildup`` or ``drop``."""

    start_ms: int
    end_ms: int
    name: str
    confidence: float


@dataclass(frozen=True)
class EnergyMark:
    """Broadband energy at one time on the timeline."""

    time_ms: int
    level: float


@dataclass(frozen=True)
class Analysis:
    """Timeline fields taken from one stored analysis."""

    track_id: str
    title: str
    duration_ms: int
    sample_rate: int
    channels: int
    analysis_version: str
    bpm: float
    beats_per_bar: int
    phrase_bars: int
    beats: tuple[BeatMark, ...]
    downbeats_ms: tuple[int, ...]
    phrases: tuple[PhraseMark, ...]
    sections: tuple[SectionMark, ...]
    energy: tuple[EnergyMark, ...]


def bar_duration_ms(bpm: float, beats_per_bar: int) -> int:
    """Length of one bar in integer milliseconds."""
    if bpm <= 0:
        raise ValueError("bpm must be positive")
    if beats_per_bar <= 0:
        raise ValueError("beats_per_bar must be positive")
    return max(1, round(beats_per_bar * 60_000 / bpm))
