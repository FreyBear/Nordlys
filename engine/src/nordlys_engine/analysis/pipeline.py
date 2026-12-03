"""Run the offline analysis for one array or one file.

The file path hashes first and returns the stored document when this analysis
version is already present, so a folder run can be stopped and continued.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from nordlys_engine.analysis.audio_io import load_audio
from nordlys_engine.analysis.beats import track_beats
from nordlys_engine.analysis.constants import (
    ANALYSIS_SCHEMA,
    ANALYSIS_VERSION,
    BEAT_THIS_CHECKPOINT,
    TARGET_SAMPLE_RATE,
)
from nordlys_engine.analysis.features import extract_features, prepare_mono
from nordlys_engine.analysis.key import detect_key
from nordlys_engine.analysis.stems import StemSeparator
from nordlys_engine.analysis.structure import detect_structure
from nordlys_engine.library.hashing import sha256_file
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.library.tags import read_tags

_DIGITS = 4


@dataclass(frozen=True)
class AnalyzeOutcome:
    """A stored or freshly computed document."""

    document: dict[str, Any]
    skipped: bool


def analyze_samples(
    samples: np.ndarray,
    sample_rate: int,
    *,
    channels: int = 1,
    feature_backend: str = "auto",
    beat_backend: str = "auto",
    device: str = "cpu",
    checkpoint: str = BEAT_THIS_CHECKPOINT,
    use_stems: bool = False,
    stem_separator: StemSeparator | None = None,
) -> dict[str, Any]:
    """Analyse mono audio already in memory. No database access."""
    original_rate = int(sample_rate)
    duration_s = float(samples.size) / float(original_rate) if original_rate else 0.0
    if original_rate:
        prepared = prepare_mono(samples, original_rate)
    else:
        prepared = np.zeros(0, dtype=np.float64)
    curves = extract_features(prepared, TARGET_SAMPLE_RATE, backend=feature_backend)
    stems_used = False
    if use_stems:
        separator = stem_separator or StemSeparator(device)
        stems = separator.separate(prepared, TARGET_SAMPLE_RATE)
        bass = extract_features(stems.bass, TARGET_SAMPLE_RATE, backend=feature_backend)
        drums = extract_features(stems.drums, TARGET_SAMPLE_RATE, backend=feature_backend)
        curves = _with_stem_curves(curves, bass.low, drums.onset_density)
        stems_used = True
    beats = track_beats(
        prepared,
        TARGET_SAMPLE_RATE,
        curves,
        backend=beat_backend,
        device=device,
        checkpoint=checkpoint,
    )
    key = detect_key(prepared, TARGET_SAMPLE_RATE)
    period = None if beats.bpm is None else 60.0 / beats.bpm
    structure = detect_structure(
        curves,
        downbeats_s=beats.downbeats_s,
        beat_period_s=period,
    )
    return {
        "schema": ANALYSIS_SCHEMA,
        "analysis_version": ANALYSIS_VERSION,
        "duration_s": round(duration_s, _DIGITS),
        "sample_rate": original_rate,
        "channels": int(channels),
        "bpm": beats.bpm,
        "beat_source": beats.source,
        "beat_confidence": beats.beat_confidence,
        "downbeat_confidence": beats.downbeat_confidence,
        "device": device if beats.source == "beat_this" or stems_used else "cpu",
        "stems_used": stems_used,
        "phrase_bars": structure.phrase_bars,
        "feature_backend": curves.backend,
        "key": None
        if key is None
        else {
            "name": key.name,
            "scale": key.scale,
            "camelot": key.camelot,
            "confidence": key.confidence,
        },
        "beats_s": _round_list(beats.beats_s),
        "downbeats_s": _round_list(beats.downbeats_s),
        "phrases": [
            {
                "start_s": round(phrase.start_s, _DIGITS),
                "end_s": round(phrase.end_s, _DIGITS),
                "bar_start": phrase.bar_start,
                "bars": phrase.bars,
            }
            for phrase in structure.phrases
        ],
        "energy": {
            "hop_s": round(curves.hop_s, 6),
            "times_s": _round_array(curves.times_s),
            "energy": _round_array(curves.energy),
            "low": _round_array(curves.low),
            "mid": _round_array(curves.mid),
            "high": _round_array(curves.high),
            "onset": _round_array(curves.onset_density),
            "centroid_hz": _round_array(curves.centroid_hz, digits=1),
        },
        "sections": [
            {
                "start_s": round(section.start_s, _DIGITS),
                "end_s": round(section.end_s, _DIGITS),
                "label": section.label,
                "confidence": section.confidence,
            }
            for section in structure.sections
        ],
        "events": [
            {
                "time_s": round(event.time_s, _DIGITS),
                "label": event.label,
                "confidence": event.confidence,
            }
            for event in structure.events
        ],
    }


def analyze_path(
    path: Path,
    store: LibraryStore,
    *,
    force: bool = False,
    feature_backend: str = "auto",
    beat_backend: str = "auto",
    device: str = "cpu",
    checkpoint: str = BEAT_THIS_CHECKPOINT,
    use_stems: bool = False,
    stem_separator: StemSeparator | None = None,
) -> AnalyzeOutcome:
    """Analyse one file, or return the stored document when it is current."""
    resolved = path.resolve()
    digest = sha256_file(resolved)
    tags = read_tags(resolved)
    if not force and store.has_analysis(digest, ANALYSIS_VERSION):
        store.update_track_location(digest, resolved, tags)
        document = store.get_document(digest, ANALYSIS_VERSION)
        if document is None:
            raise RuntimeError(f"missing stored analysis for {digest}")
        return AnalyzeOutcome(document, skipped=True)
    loaded = load_audio(resolved)
    document = analyze_samples(
        loaded.samples,
        loaded.sample_rate,
        channels=loaded.channels,
        feature_backend=feature_backend,
        beat_backend=beat_backend,
        device=device,
        checkpoint=checkpoint,
        use_stems=use_stems,
        stem_separator=stem_separator,
    )
    document.update(
        {
            "content_sha256": digest,
            "isrc": tags.isrc,
            "path": str(resolved),
            "title": tags.title,
            "artist": tags.artist,
            "album": tags.album,
            "genre": tags.genre,
            "year": tags.year,
        }
    )
    store.save_document(document)
    return AnalyzeOutcome(document, skipped=False)


def _with_stem_curves(
    curves: Any,
    bass_low: np.ndarray,
    drum_onset: np.ndarray,
) -> Any:
    from dataclasses import replace

    return replace(
        curves,
        low=_match(curves.times_s, curves.hop_s, bass_low),
        onset_density=_match(curves.times_s, curves.hop_s, drum_onset),
    )


def _match(times: np.ndarray, hop_s: float, values: np.ndarray) -> np.ndarray:
    if values.size == times.size:
        return values
    if values.size == 0 or times.size == 0:
        return np.zeros(times.size, dtype=np.float64)
    source_times = np.arange(values.size, dtype=np.float64) * hop_s
    return np.interp(times, source_times, values)


def _round_list(values: tuple[float, ...], digits: int = _DIGITS) -> list[float]:
    return [round(float(value), digits) for value in values]


def _round_array(values: np.ndarray, digits: int = _DIGITS) -> list[float]:
    if values.size == 0:
        return []
    rounded = np.round(np.asarray(values, dtype=np.float64), digits)
    return [float(item) for item in rounded]
