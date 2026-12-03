"""Read a Phase 1 ``analysis/0.1`` document into the timeline view.

Times in the database are seconds. The timeline uses integer milliseconds.
Dense energy curves (one frame hop) are sampled on the downbeats so a
16-bar horizon does not publish thousands of points. A curve that is
already about one sample per bar is kept as stored.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from typing import Any

from nordlys_engine.analysis.constants import ANALYSIS_VERSION
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.timeline.model import (
    Analysis,
    BeatMark,
    EnergyMark,
    PhraseMark,
    SectionMark,
    bar_duration_ms,
)


class AnalysisNotFoundError(Exception):
    """The library has no current analysis for this track id."""

    def __init__(self, track_id: str) -> None:
        super().__init__(f"no analysis stored for {track_id}")
        self.track_id = track_id


def load_document(store: LibraryStore, track_id: str) -> dict[str, Any]:
    """Load ``hash:<sha256>``, a bare hash, or ``isrc:<code>``."""
    if track_id.startswith("isrc:"):
        code = track_id.removeprefix("isrc:")
        matches = store.find_by_isrc(code)
        current = [item for item in matches if item.get("analysis_version") == ANALYSIS_VERSION]
        chosen = current or matches
        if not chosen:
            raise AnalysisNotFoundError(track_id)
        return chosen[0]
    digest = track_id.removeprefix("hash:")
    document = store.get_document(digest, ANALYSIS_VERSION)
    if document is None:
        raise AnalysisNotFoundError(track_id)
    return document


def analysis_from_document(document: Mapping[str, Any]) -> Analysis:
    """Map one stored document. ``bpm`` is taken from the document or the beat spacing."""
    beats_s = _floats(document.get("beats_s"))
    downbeats_s = _floats(document.get("downbeats_s"))
    phrases = _mappings(document.get("phrases"))
    phrase_bars = int(document.get("phrase_bars") or 8)
    beats_per_bar = _beats_per_bar(beats_s, downbeats_s)
    bpm = _bpm(document.get("bpm"), beats_s, downbeats_s, beats_per_bar)
    beat_marks = tuple(_beat_marks(beats_s, downbeats_s, phrases, phrase_bars))
    phrase_marks = tuple(_phrase_marks(phrases))
    sections = tuple(_sections(_mappings(document.get("sections"))))
    energy = _energy(_mapping(document.get("energy")), downbeats_s, bpm, beats_per_bar)
    title = document.get("title")
    return Analysis(
        track_id=_track_id(document),
        title="" if title is None else str(title),
        duration_ms=_ms(float(document.get("duration_s") or 0.0)),
        sample_rate=int(document.get("sample_rate") or 48_000),
        channels=int(document.get("channels") or 2),
        analysis_version=str(document.get("analysis_version") or ANALYSIS_VERSION),
        bpm=bpm,
        beats_per_bar=beats_per_bar,
        phrase_bars=phrase_bars,
        beats=beat_marks,
        downbeats_ms=tuple(_ms(item) for item in downbeats_s),
        phrases=phrase_marks,
        sections=sections,
        energy=energy,
    )


def _track_id(document: Mapping[str, Any]) -> str:
    isrc = document.get("isrc")
    if isinstance(isrc, str) and isrc:
        return f"isrc:{isrc}"
    return f"hash:{document.get('content_sha256', '')}"


def _beat_marks(
    beats_s: Sequence[float],
    downbeats_s: Sequence[float],
    phrases: Sequence[Mapping[str, Any]],
    phrase_bars: int,
) -> list[BeatMark]:
    marks: list[BeatMark] = []
    for time_s in beats_s:
        bar = _bar_number(time_s, downbeats_s)
        start = downbeats_s[bar - 1] if downbeats_s else 0.0
        end = downbeats_s[bar] if bar < len(downbeats_s) else float("inf")
        beat_in_bar = sum(
            1 for other in beats_s if start - 1e-4 <= other <= time_s + 1e-4 and other < end
        )
        if beat_in_bar < 1:
            beat_in_bar = 1
        phrase_number, inside = _phrase_place(bar, phrases, phrase_bars)
        marks.append(
            BeatMark(
                time_ms=_ms(time_s),
                beat_in_bar=beat_in_bar,
                bar=bar,
                phrase_bar=inside,
                phrase=phrase_number,
            )
        )
    return marks


def _bar_number(time_s: float, downbeats_s: Sequence[float]) -> int:
    if not downbeats_s:
        return 1
    bar = 1
    for index, downbeat in enumerate(downbeats_s):
        if time_s + 1e-4 >= downbeat:
            bar = index + 1
        else:
            break
    return bar


def _phrase_place(
    bar: int, phrases: Sequence[Mapping[str, Any]], phrase_bars: int
) -> tuple[int, int]:
    for index, phrase in enumerate(phrases, start=1):
        start = int(phrase.get("bar_start") or 1)
        length = int(phrase.get("bars") or phrase_bars)
        if start <= bar < start + length:
            return index, bar - start + 1
    if phrase_bars < 1:
        return 1, 1
    return (bar - 1) // phrase_bars + 1, (bar - 1) % phrase_bars + 1


def _phrase_marks(phrases: Sequence[Mapping[str, Any]]) -> list[PhraseMark]:
    marks: list[PhraseMark] = []
    for index, phrase in enumerate(phrases, start=1):
        marks.append(
            PhraseMark(
                time_ms=_ms(float(phrase.get("start_s") or 0.0)),
                phrase=index,
                bar=int(phrase.get("bar_start") or 1),
                bars=int(phrase.get("bars") or 1),
            )
        )
    return marks


def _sections(sections: Sequence[Mapping[str, Any]]) -> list[SectionMark]:
    marks: list[SectionMark] = []
    for section in sections:
        marks.append(
            SectionMark(
                start_ms=_ms(float(section.get("start_s") or 0.0)),
                end_ms=_ms(float(section.get("end_s") or 0.0)),
                name=str(section.get("label") or "section"),
                confidence=float(section.get("confidence") or 0.0),
            )
        )
    return marks


def _energy(
    energy: Mapping[str, Any],
    downbeats_s: Sequence[float],
    bpm: float,
    beats_per_bar: int,
) -> tuple[EnergyMark, ...]:
    times = _floats(energy.get("times_s"))
    levels = _floats(energy.get("energy"))
    count = min(len(times), len(levels))
    if count == 0:
        return ()
    times = times[:count]
    levels = levels[:count]
    gaps = [times[index + 1] - times[index] for index in range(count - 1)]
    bar_s = bar_duration_ms(bpm, beats_per_bar) / 1000
    median_gap = statistics.median(gaps) if gaps else bar_s
    if not downbeats_s or median_gap >= bar_s * 0.5:
        return tuple(
            EnergyMark(_ms(time_s), round(level, 4))
            for time_s, level in zip(times, levels, strict=True)
        )
    marks: list[EnergyMark] = []
    for downbeat in downbeats_s:
        nearest = min(range(count), key=lambda index: abs(times[index] - downbeat))
        marks.append(EnergyMark(_ms(downbeat), round(levels[nearest], 4)))
    return tuple(marks)


def _beats_per_bar(beats_s: Sequence[float], downbeats_s: Sequence[float]) -> int:
    if len(downbeats_s) < 2:
        return 4
    counts: list[int] = []
    for index in range(len(downbeats_s) - 1):
        start, end = downbeats_s[index], downbeats_s[index + 1]
        counts.append(sum(1 for time_s in beats_s if start - 1e-4 <= time_s < end - 1e-4))
    positive = [count for count in counts if count > 0]
    if not positive:
        return 4
    return max(set(positive), key=positive.count)


def _bpm(
    raw: object,
    beats_s: Sequence[float],
    downbeats_s: Sequence[float],
    beats_per_bar: int,
) -> float:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool) and float(raw) > 0:
        return float(raw)
    spacing = downbeats_s if len(downbeats_s) >= 2 else beats_s
    if len(spacing) >= 2:
        gaps = [spacing[index + 1] - spacing[index] for index in range(len(spacing) - 1)]
        gap = statistics.median(gaps)
        if gap > 0:
            per_beat = gap if spacing is beats_s else gap / beats_per_bar
            if per_beat > 0:
                return 60.0 / per_beat
    return 120.0


def _ms(seconds: float) -> int:
    return int(round(seconds * 1000))


def _floats(value: object) -> list[float]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return []
    return [float(item) for item in value]


def _mappings(value: object) -> list[Mapping[str, Any]]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return []
    return [item for item in value if isinstance(item, Mapping)]


def _mapping(value: object) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    return {}
