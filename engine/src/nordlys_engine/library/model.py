"""Analysis records stored for one track.

Phase 1 writes these. Phase 2 only reads them. Beat times are integer
milliseconds on the track clock.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BeatMark:
    """One beat from the stored analysis."""

    time_ms: int
    beat_in_bar: int
    bar: int


@dataclass(frozen=True)
class SectionMark:
    """A named span such as ``intro``, ``buildup`` or ``drop``."""

    start_ms: int
    end_ms: int
    name: str
    confidence: float


@dataclass(frozen=True)
class EnergyMark:
    """Broadband energy at one time. Band columns are optional."""

    time_ms: int
    level: float
    low: float | None = None
    mid: float | None = None
    high: float | None = None


@dataclass(frozen=True)
class Analysis:
    """Everything the timeline needs from one analysed track."""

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
    sections: tuple[SectionMark, ...]
    energy: tuple[EnergyMark, ...]


def bar_duration_ms(bpm: float, beats_per_bar: int) -> int:
    """Length of one bar in integer milliseconds."""
    if bpm <= 0:
        raise ValueError("bpm must be positive")
    if beats_per_bar <= 0:
        raise ValueError("beats_per_bar must be positive")
    return max(1, round(beats_per_bar * 60_000 / bpm))


def phrase_bar(bar: int, phrase_bars: int) -> int:
    """1-based bar index inside the phrase."""
    if bar <= 0 or phrase_bars <= 0:
        raise ValueError("bar and phrase_bars must be positive")
    return (bar - 1) % phrase_bars + 1


def phrase_index(bar: int, phrase_bars: int) -> int:
    """1-based phrase number for a bar."""
    if bar <= 0 or phrase_bars <= 0:
        raise ValueError("bar and phrase_bars must be positive")
    return (bar - 1) // phrase_bars + 1
