"""Phase 1 documents with a regular grid, saved through the real library."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nordlys_engine.analysis.constants import ANALYSIS_VERSION
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.timeline.from_analysis import analysis_from_document
from nordlys_engine.timeline.model import Analysis


def regular_document(
    *,
    bpm: float = 120.0,
    bars: int = 32,
    beats_per_bar: int = 4,
    phrase_bars: int = 8,
    drop_bar: int = 17,
    sample_rate: int = 48_000,
) -> dict[str, Any]:
    """One ``analysis/0.1`` document. Times are seconds, as Phase 1 stores them."""
    bar_s = beats_per_bar * 60.0 / bpm
    beat_s = 60.0 / bpm
    duration_s = bars * bar_s
    beats = [round(index * beat_s, 4) for index in range(bars * beats_per_bar)]
    downbeats = [round(index * bar_s, 4) for index in range(bars)]
    phrases = []
    for start in range(1, bars + 1, phrase_bars):
        count = min(phrase_bars, bars - start + 1)
        phrases.append(
            {
                "start_s": round((start - 1) * bar_s, 4),
                "end_s": round((start - 1 + count) * bar_s, 4),
                "bar_start": start,
                "bars": count,
            }
        )
    intro_end = min(drop_bar, phrase_bars + 1)
    drop_end = min(bars + 1, drop_bar + phrase_bars)

    def at(bar: int) -> float:
        return round((bar - 1) * bar_s, 4)

    sections = [
        {"start_s": at(1), "end_s": at(intro_end), "label": "intro", "confidence": 1.0},
        {"start_s": at(intro_end), "end_s": at(drop_bar), "label": "buildup", "confidence": 1.0},
        {"start_s": at(drop_bar), "end_s": at(drop_end), "label": "drop", "confidence": 1.0},
    ]
    if drop_end <= bars:
        sections.append(
            {
                "start_s": at(drop_end),
                "end_s": round(duration_s, 4),
                "label": "outro",
                "confidence": 1.0,
            }
        )
    levels = [_level(bar, drop_bar, drop_end, intro_end) for bar in range(1, bars + 1)]
    zeros = [0.0] * len(levels)
    return {
        "schema": "analysis/0.1",
        "analysis_version": ANALYSIS_VERSION,
        "content_sha256": f"grid-{bpm}-{bars}-{drop_bar}-{phrase_bars}",
        "isrc": None,
        "path": "synthetic-grid.wav",
        "title": "Synthetic grid",
        "artist": None,
        "album": None,
        "genre": None,
        "year": None,
        "duration_s": round(duration_s, 4),
        "sample_rate": sample_rate,
        "channels": 2,
        "bpm": bpm,
        "beat_source": "synthetic",
        "beat_confidence": 1.0,
        "downbeat_confidence": 1.0,
        "device": "cpu",
        "stems_used": False,
        "phrase_bars": phrase_bars,
        "feature_backend": "synthetic",
        "key": None,
        "beats_s": beats,
        "downbeats_s": downbeats,
        "phrases": phrases,
        "energy": {
            "hop_s": round(bar_s, 6),
            "times_s": downbeats,
            "energy": levels,
            "low": levels,
            "mid": levels,
            "high": levels,
            "onset": zeros,
            "centroid_hz": zeros,
        },
        "sections": sections,
    }


def stored_analysis(path: Path, **kwargs: object) -> tuple[LibraryStore, Analysis]:
    """Save a grid with the Phase 1 store and read it back."""
    document = regular_document(**kwargs)  # type: ignore[arg-type]
    store = LibraryStore(path)
    store.save_document(document)
    loaded = store.get_document(str(document["content_sha256"]), ANALYSIS_VERSION)
    assert loaded is not None
    return store, analysis_from_document(loaded)


def _level(bar: int, drop_bar: int, drop_end: int, intro_end: int) -> float:
    if bar < intro_end:
        return 0.2
    if bar < drop_bar:
        span = max(1, drop_bar - intro_end)
        return round(0.2 + (bar - intro_end) * (0.6 / span), 4)
    if bar < drop_end:
        return 1.0
    return 0.4
